from rest_framework.throttling import ScopedRateThrottle


class BuyerAPIThrottle(ScopedRateThrottle):
    def get_cache_key(self, request, view):
        buyer = request.auth
        ident = str(buyer.pk) if getattr(buyer, "pk", None) else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
