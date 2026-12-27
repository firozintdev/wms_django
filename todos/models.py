from django.db import models


class Todo(models.Model):
    title = models.CharField(max_length=255)
    image = models.ImageField(upload_to="todos/%Y/%m/", blank=True, null=True)
    is_done = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["is_done", "-created_at"]

    def __str__(self) -> str:
        return self.title
