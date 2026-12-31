from django.db import migrations


def ensure_coordinates_unique_index(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'djongo':
        return

    area_model = apps.get_model('attendance', 'AuthorizedArea')
    collection = connection.connection[area_model._meta.db_table]
    coordinate_keys = [('latitude', 1), ('longitude', 1)]
    for index in collection.list_indexes():
        if list(index.get('key', {}).items()) == coordinate_keys:
            if index.get('unique'):
                return
            collection.drop_index(index['name'])

    collection.create_index(
        [('latitude', 1), ('longitude', 1)],
        unique=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('attendance', '0023_ensure_authorizedarea_areaname_unique_index'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(
                    ensure_coordinates_unique_index,
                    migrations.RunPython.noop,
                ),
            ],
            state_operations=[
                migrations.AlterUniqueTogether(
                    name='authorizedarea',
                    unique_together={('latitude', 'longitude')},
                ),
            ],
        ),
    ]
