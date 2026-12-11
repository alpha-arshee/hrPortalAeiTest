from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('attendance', '0016_biometriclog_punch_out_date_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='biometriclog',
            name='punch_out_latitude',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='biometriclog',
            name='punch_out_longitude',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='biometriclog',
            name='punch_out_location_accuracy',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='biometriclog',
            name='punch_out_location_address',
            field=models.CharField(blank=True, max_length=500, null=True),
        ),
    ]
