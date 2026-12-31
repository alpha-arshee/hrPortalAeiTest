from django.db import migrations


def ensure_area_name_unique_index(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'djongo':
        return

    area_model = apps.get_model('attendance', 'AuthorizedArea')
    collection = connection.connection[area_model._meta.db_table]
    for index in collection.list_indexes():
        index_keys = list(index.get('key', {}).items())
        if index_keys == [('areaName', 1)]:
            if index.get('unique'):
                return
            collection.drop_index(index['name'])

    collection.create_index('areaName', unique=True)


class Migration(migrations.Migration):

    dependencies = [
        ('attendance', '0022_drop_legacy_authorizedarea_name_index'),
    ]

    operations = [
        migrations.RunPython(
            ensure_area_name_unique_index,
            migrations.RunPython.noop,
        ),
    ]
