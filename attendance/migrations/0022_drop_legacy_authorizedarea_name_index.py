from django.db import migrations


def drop_legacy_area_name_index(apps, schema_editor):
    connection = schema_editor.connection
    if connection.vendor != 'djongo':
        return

    area_model = apps.get_model('attendance', 'AuthorizedArea')
    collection = connection.connection[area_model._meta.db_table]
    for index in collection.list_indexes():
        index_keys = list(index.get('key', {}).items())
        if index.get('unique') and index_keys == [('name', 1)]:
            collection.drop_index(index['name'])


class Migration(migrations.Migration):

    dependencies = [
        ('attendance', '0021_authorizedarea_users'),
    ]

    operations = [
        migrations.RunPython(
            drop_legacy_area_name_index,
            migrations.RunPython.noop,
        ),
    ]
