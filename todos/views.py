from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Todo

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB


def index(request):
    error = None
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        image = request.FILES.get("image")

        if image:
            ext = "." + image.name.rsplit(".", 1)[-1].lower() if "." in image.name else ""
            if ext not in ALLOWED_EXTENSIONS:
                error = "Only JPG, PNG, or WebP images are allowed."
            elif image.size > MAX_IMAGE_BYTES:
                error = "Image must be 5 MB or smaller."

        if error:
            todos = Todo.objects.all()
            remaining = todos.filter(is_done=False).count()
            return render(
                request,
                "todos/index.html",
                {"todos": todos, "remaining": remaining, "error": error},
            )

        if title:
            Todo.objects.create(title=title, image=image)
        return redirect("todos:index")

    todos = Todo.objects.all()
    remaining = todos.filter(is_done=False).count()
    return render(request, "todos/index.html", {"todos": todos, "remaining": remaining})


@require_POST
def toggle_todo(request, pk: int):
    todo = get_object_or_404(Todo, pk=pk)
    todo.is_done = not todo.is_done
    todo.save(update_fields=["is_done"])
    return redirect("todos:index")


@require_POST
def delete_todo(request, pk: int):
    todo = get_object_or_404(Todo, pk=pk)
    todo.delete()
    return redirect("todos:index")
