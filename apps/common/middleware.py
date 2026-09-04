from datetime import timedelta

from django.utils import timezone


class LastSeenMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        if request.user.is_authenticated:
            now = timezone.now()

            if (
                request.user.last_seen is None
                or now - request.user.last_seen > timedelta(minutes=5)
            ):
                request.user.last_seen = now
                request.user.save(update_fields=["last_seen"])

        return response
