from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('attendance', '0024_unique_authorizedarea_coordinates'),
    ]

    operations = [
        migrations.AddField(
            model_name='authorizedarea',
            name='location_address',
            field=models.CharField(blank=True, max_length=500, null=True),
        ),
    ]
