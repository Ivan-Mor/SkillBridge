from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from rest_framework.exceptions import PermissionDenied

from accounts.adapters import SocialAccountAdapter

User = get_user_model()


def _sociallogin(user, emails):
    """Заглушка SocialLogin: user + email_addresses из ответа провайдера."""
    login = MagicMock()
    login.user = user
    login.email_addresses = [
        SimpleNamespace(email=email, verified=verified) for email, verified in emails
    ]
    return login


@pytest.mark.django_db
def test_blocked_user_rejected():
    user = User.objects.create_user(email="blocked@example.com", password="pa55word!")
    user.is_blocked = True
    user.save(update_fields=["is_blocked"])

    with pytest.raises(PermissionDenied):
        SocialAccountAdapter().pre_social_login(None, _sociallogin(user, []))


@pytest.mark.django_db
def test_inactive_user_activated_and_email_marked_verified():
    user = User.objects.create_user(email="pending@example.com", password="pa55word!", is_active=False)

    SocialAccountAdapter().pre_social_login(None, _sociallogin(user, []))

    user.refresh_from_db()
    assert user.is_active
    address = EmailAddress.objects.get(user=user)
    assert address.verified and address.primary


@pytest.mark.django_db
def test_active_user_email_synced_without_changes():
    user = User.objects.create_user(email="active@example.com", password="pa55word!")

    SocialAccountAdapter().pre_social_login(None, _sociallogin(user, []))

    user.refresh_from_db()
    assert user.is_active
    assert EmailAddress.objects.filter(user=user, verified=True).exists()


@pytest.mark.django_db
def test_new_user_login_is_noop():
    user = User()  # транзиентный (pk is None) — пойдёт в signup

    SocialAccountAdapter().pre_social_login(None, _sociallogin(user, [("n@x.com", True)]))


@pytest.mark.django_db
def test_signup_open_only_with_verified_provider_email():
    adapter = SocialAccountAdapter()
    login = _sociallogin(None, [("ok@x.com", True)])
    assert adapter.is_open_for_signup(None, login) is True

    unverified = _sociallogin(None, [("bad@x.com", False)])
    with pytest.raises(PermissionDenied):
        adapter.is_open_for_signup(None, unverified)
