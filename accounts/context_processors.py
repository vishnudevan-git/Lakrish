def active_role(request):
    """Inject active_role, dark_mode, and pending reset count into every template context."""
    if request.user.is_authenticated:
        role = request.session.get('active_role')
        allowed = request.user.get_roles_list()
        if not role or role not in allowed:
            role = request.user.role
            request.session['active_role'] = role

        # Apply saved language preference
        pref_lang = request.user.preferred_language
        if pref_lang and request.session.get('_language') != pref_lang:
            from django.utils.translation import activate
            activate(pref_lang)
            request.session['_language'] = pref_lang

        # Pending password reset notifications
        pending_resets = 0
        if role == 'admin' or request.user.is_superuser:
            from accounts.models import PasswordResetRequest
            pending_resets = PasswordResetRequest.objects.filter(status='pending').count()
        elif role == 'distributor':
            try:
                from accounts.models import PasswordResetRequest
                dist = request.user.distributor_profile
                pending_resets = PasswordResetRequest.objects.filter(
                    status='pending', user__distributor=dist
                ).count()
            except Exception:
                pass

        return {
            'active_role': role,
            'user_roles': allowed,
            'has_multiple_roles': len(allowed) > 1,
            'pending_resets': pending_resets,
            'dark_mode': request.user.dark_mode,
        }
    return {
        'active_role': None, 'user_roles': [], 'has_multiple_roles': False,
        'pending_resets': 0, 'dark_mode': False,
    }
