from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('attendance', '0020_rename_radius_meters_authorizedarea_radius'),
    ]

    operations = [
        migrations.AddField(
            model_name='authorizedarea',
            name='users',
            field=models.ManyToManyField(
                blank=True,
                related_name='authorized_areas',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
