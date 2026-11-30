import re
from django.utils import timezone
from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from datetime import timedelta

from .models import Location, MovementLog, OccupancySnapshot, Pallet, Shuttle, User
from .permissions import role_required


# ---------- helpers ----------

def user_data(user):
    return {'id': user.id, 'username': user.username, 'role': user.role}


def pallet_data(pallet):
    return {
        'id': pallet.id,
        'pallet_number': pallet.pallet_number,
        'barcode': pallet.barcode,
        'item_name': pallet.item_name,
        'quantity': pallet.quantity,
        'loaded_at': pallet.loaded_at,
    }


def location_data(location):
    pallet = getattr(location, 'pallet', None)
    return {
        'code': location.code,
        'is_transfer': location.is_transfer,
        'occupied': pallet is not None,
        'pallet': pallet_data(pallet) if pallet else None,
    }


def parse_quantity(value):
    """Return a positive int, or None if the value is not valid."""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    try:
        quantity = int(value)
    except ValueError:
        return None
    return quantity if quantity > 0 else None


# ---------- auth ----------

@api_view(['GET'])
@permission_classes([AllowAny])
def health(request):
    return Response({'status': 'ok'})


@api_view(['POST'])
@permission_classes([AllowAny])
def login(request):
    username = request.data.get('username', '')
    password = request.data.get('password', '')
    user = authenticate(request, username=username, password=password)
    if user is None:
        return Response({'detail': 'Invalid username or password.'}, status=401)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({'token': token.key, 'user': user_data(user)})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def logout(request):
    request.user.auth_token.delete()
    return Response(status=204)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def me(request):
    return Response(user_data(request.user))


# ---------- warehouse ----------

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def warehouse_map(request):
    locations = Location.objects.select_related('pallet').order_by('code')
    return Response([location_data(loc) for loc in locations])


@api_view(['POST'])
@permission_classes([role_required('admin', 'technician')])
def load_pallet(request):
    data = request.data
    if not hasattr(data, 'get'):
        return Response({'detail': 'Invalid input.'}, status=400)

    pallet_number = str(data.get('pallet_number', '')).strip()
    barcode = str(data.get('barcode', '')).strip()
    item_name = str(data.get('item_name', '')).strip()
    code = str(data.get('location', '')).strip().upper()
    quantity = parse_quantity(data.get('quantity'))

    # 1. Validate every field and report all problems together.
    errors = {}
    if not pallet_number or len(pallet_number) > 50:
        errors['pallet_number'] = 'Required, max 50 characters.'
    if not barcode or len(barcode) > 100:
        errors['barcode'] = 'Required, max 100 characters.'
    if not item_name or len(item_name) > 200:
        errors['item_name'] = 'Required, max 200 characters.'
    if quantity is None:
        errors['quantity'] = 'Must be a whole number greater than 0.'
    if not code:
        errors['location'] = 'Required.'
    if errors:
        return Response({'detail': 'Invalid input.', 'errors': errors}, status=400)

    # 2. Check business rules and save, all-or-nothing.
    try:
        with transaction.atomic():
            try:
                location = Location.objects.select_for_update().get(code=code)
            except Location.DoesNotExist:
                return Response({'detail': f'Location {code} does not exist.'}, status=404)
            if location.is_transfer:
                return Response(
                    {'detail': 'A1 is the transfer point and cannot store pallets.'}, status=400)
            if Pallet.objects.filter(location=location).exists():
                return Response({'detail': f'Location {code} is already occupied.'}, status=409)
            if Pallet.objects.filter(pallet_number=pallet_number, is_active=True).exists():
                return Response({'detail': 'Pallet number is already in stock.'}, status=409)
            if Pallet.objects.filter(barcode=barcode, is_active=True).exists():
                return Response({'detail': 'Barcode is already in stock.'}, status=409)

            pallet = Pallet.objects.create(
                pallet_number=pallet_number, barcode=barcode, item_name=item_name,
                quantity=quantity, location=location,
            )
            MovementLog.objects.create(
                pallet=pallet, action=MovementLog.Action.LOAD,
                location_code=code, performed_by=request.user,
            )
    except IntegrityError:
        return Response({'detail': 'Conflict: location or pallet was just taken.'}, status=409)

    location.refresh_from_db()
    return Response(location_data(location), status=201)

@api_view(['POST'])
@permission_classes([role_required('admin', 'technician')])
def unload_pallet(request):
    data = request.data
    if not hasattr(data, 'get'):
        return Response({'detail': 'Invalid input.'}, status=400)

    code = str(data.get('location', '')).strip().upper()
    if not code:
        return Response(
            {'detail': 'Invalid input.', 'errors': {'location': 'Required.'}}, status=400)

    with transaction.atomic():
        try:
            location = Location.objects.select_for_update().get(code=code)
        except Location.DoesNotExist:
            return Response({'detail': f'Location {code} does not exist.'}, status=404)

        pallet = Pallet.objects.filter(location=location, is_active=True).first()
        if pallet is None:
            return Response({'detail': f'Location {code} is already empty.'}, status=409)

        pallet.is_active = False
        pallet.location = None
        pallet.unloaded_at = timezone.now()
        pallet.save()
        MovementLog.objects.create(
            pallet=pallet, action=MovementLog.Action.UNLOAD,
            location_code=code, performed_by=request.user,
        )

    return Response({'detail': f'Pallet {pallet.pallet_number} unloaded from {code}.'})

# ---------- shuttle ----------

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def shuttle_status(request):
    shuttle = Shuttle.objects.order_by('id').first()
    if shuttle is None:
        return Response({'detail': 'No shuttle configured.'}, status=404)
    return Response({
        'identifier': shuttle.identifier,
        'status': shuttle.status,
        'battery_percent': shuttle.battery_percent,
    })


# ---------- auditor dashboard ----------

@api_view(['GET'])
@permission_classes([role_required('admin', 'auditor')])
def dashboard(request):
    total = Location.objects.filter(is_transfer=False).count()
    pallets = (
        Pallet.objects
        .filter(is_active=True, location__isnull=False, location__is_transfer=False)
        .select_related('location')
        .order_by('location__code')
    )
    occupied = pallets.count()

    # 7 daily points: today is live, the previous 6 days come from stored snapshots.
    today = timezone.localdate()
    snapshots = {
        s.date: s for s in OccupancySnapshot.objects.filter(
            date__gte=today - timedelta(days=6), date__lt=today)
    }
    history = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        if offset == 0:
            point = {'occupied': occupied, 'free': total - occupied, 'source': 'live'}
        elif day in snapshots:
            snap = snapshots[day]
            point = {'occupied': snap.occupied, 'free': snap.free, 'source': 'snapshot'}
        else:
            point = {'occupied': None, 'free': None, 'source': 'missing'}
        history.append({'date': day.isoformat(), **point})

    recent = (
        MovementLog.objects
        .select_related('pallet', 'performed_by')
        .order_by('-timestamp')[:10]
    )

    return Response({
        'total_storage': total,
        'occupied': occupied,
        'free': total - occupied,
        'history': history,
        'pallets': [
            {**pallet_data(p), 'location': p.location.code} for p in pallets
        ],
        'recent_movements': [
            {
                'action': m.action,
                'pallet_number': m.pallet.pallet_number,
                'location': m.location_code,
                'by': m.performed_by.username if m.performed_by else None,
                'timestamp': m.timestamp,
            } for m in recent
        ],
    })

# ---------- admin: user management ----------

USERNAME_RE = re.compile(r'^[A-Za-z0-9_.@+-]{3,150}$')
ASSIGNABLE_ROLES = (User.Role.AUDITOR, User.Role.TECHNICIAN)


def password_error(password):
    """Return an error message, or None if the password is acceptable."""
    if (not isinstance(password, str)
            or not 12 <= len(password) <= 128
            or any(ch.isspace() for ch in password)):
        return 'Must be 12-128 characters with no spaces.'
    return None


def admin_user_data(user):
    return {
        'id': user.id,
        'username': user.username,
        'role': user.role,
        'is_active': user.is_active,
        'date_joined': user.date_joined,
    }


def get_target_user(user_id):
    return User.objects.filter(pk=user_id).first()


@api_view(['GET', 'POST'])
@permission_classes([role_required('admin')])
def users_collection(request):
    if request.method == 'GET':
        users = User.objects.order_by('username')
        return Response([admin_user_data(u) for u in users])

    data = request.data
    if not hasattr(data, 'get'):
        return Response({'detail': 'Invalid input.'}, status=400)

    username = str(data.get('username', '')).strip()
    password = data.get('password', '')
    role = data.get('role', '')

    errors = {}
    if not USERNAME_RE.match(username):
        errors['username'] = '3-150 characters: letters, digits and _ . @ + -'
    if password_error(password):
        errors['password'] = password_error(password)
    if role not in ASSIGNABLE_ROLES:
        errors['role'] = 'Must be auditor or technician.'
    if errors:
        return Response({'detail': 'Invalid input.', 'errors': errors}, status=400)

    if User.objects.filter(username__iexact=username).exists():
        return Response({'detail': 'That username is already taken.'}, status=409)
    try:
        user = User.objects.create_user(username=username, password=password, role=role)
    except IntegrityError:
        return Response({'detail': 'That username is already taken.'}, status=409)
    return Response(admin_user_data(user), status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([role_required('admin')])
def user_detail(request, user_id):
    target = get_target_user(user_id)
    if target is None:
        return Response({'detail': 'User not found.'}, status=404)
    if target.role == User.Role.ADMIN:
        return Response(
            {'detail': 'Admin accounts cannot be changed or removed here.'}, status=403)

    if request.method == 'DELETE':
        target.is_active = False
        target.save(update_fields=['is_active'])
        Token.objects.filter(user=target).delete()
        return Response(status=204)

    data = request.data
    role = data.get('role', '') if hasattr(data, 'get') else ''
    if role not in ASSIGNABLE_ROLES:
        return Response({
            'detail': 'Invalid input.',
            'errors': {'role': 'Must be auditor or technician.'},
        }, status=400)
    target.role = role
    target.save(update_fields=['role'])
    return Response(admin_user_data(target))


@api_view(['POST'])
@permission_classes([role_required('admin')])
def user_password(request, user_id):
    target = get_target_user(user_id)
    if target is None:
        return Response({'detail': 'User not found.'}, status=404)
    if target.role == User.Role.ADMIN and target.id != request.user.id:
        return Response({'detail': 'Another admin\'s password cannot be reset here.'}, status=403)

    data = request.data
    password = data.get('password', '') if hasattr(data, 'get') else ''
    if password_error(password):
        return Response({
            'detail': 'Invalid input.',
            'errors': {'password': password_error(password)},
        }, status=400)

    target.set_password(password)
    target.save(update_fields=['password'])
    if target.id != request.user.id:
        Token.objects.filter(user=target).delete()   # force them to log in again
    return Response({'detail': 'Password updated.'})