from django.db import models


class HealthProblem(models.Model):
    """Canonical list of health problem names selectable in Clinic activities."""
    name = models.CharField(max_length=180)
    name_key = models.CharField(max_length=180, unique=True, editable=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def save(self, *args, **kwargs):
        self.name = ' '.join(self.name.strip().split())
        self.name_key = self.name.casefold()
        if not self.name:
            raise ValueError('Health problem name cannot be blank.')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name
