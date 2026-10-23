from allauth.account.models import EmailAddress
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from rest_framework.exceptions import PermissionDenied


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    """
    Политики соц-логина (линковка по verified email реализована самим
    allauth через SOCIALACCOUNT_EMAIL_AUTHENTICATION(+AUTO_CONNECT)):
    здесь — блокировка, активация и синхронизация EmailAddress.
    """

    def pre_social_login(self, request, sociallogin):
        # Хук вызывается после sociallogin.lookup(): user — либо найденный
        # локальный юзер, либо транзиентный (pk is None) для нового signup.
        user = sociallogin.user
        if user is None or user.pk is None:
            return

        if user.is_blocked:
            raise PermissionDenied({"detail": "Аккаунт заблокирован."})

        if not user.is_active:
            # Провайдер подтвердил email — аккаунт из парольной регистрации
            # (1.4, is_active=False) считается активированным, письмо не нужно.
            user.is_active = True
            user.save(update_fields=["is_active"])

        # allauth держит verified-статус в своей таблице EmailAddress, которую
        # парольная регистрация не заполняет. Без этой записи wipe_password
        # при email-линковке сотрёт пароль у валидных юзеров из 1.4.
        EmailAddress.objects.update_or_create(
            user=user,
            email=user.email,
            defaults={"verified": True, "primary": True},
        )

    def is_open_for_signup(self, request, sociallogin):
        # Создавать аккаунты только по провайдер-подтверждённому email —
        # иначе email можно указать чужой и захватить аккаунт позже линковкой.
        # PermissionDenied вместо False: False влечёт SignupClosedException,
        # который dj-rest-auth обходит и продолжает signup.
        if not any(e.verified for e in sociallogin.email_addresses):
            raise PermissionDenied(
                {"detail": "Провайдер не подтвердил email — регистрация невозможна."}
            )
        return True
