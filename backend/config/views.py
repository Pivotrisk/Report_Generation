from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def frontend_home(request):
    frontend_file = settings.BASE_DIR.parent / "frontend" / "index.html"

    with open(frontend_file, "r", encoding="utf-8") as file:
        return HttpResponse(file.read())