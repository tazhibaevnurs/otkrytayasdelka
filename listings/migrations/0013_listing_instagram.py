from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0012_backfill_published_at_and_rate'),
    ]

    operations = [
        migrations.AddField(
            model_name='listing',
            name='instagram_cover',
            field=models.ImageField(blank=True, null=True, upload_to='listings/instagram/', verbose_name='Обложка Instagram'),
        ),
        migrations.AddField(
            model_name='listing',
            name='instagram_media_id',
            field=models.CharField(blank=True, max_length=64, verbose_name='ID поста Instagram'),
        ),
        migrations.AddField(
            model_name='listing',
            name='instagram_url',
            field=models.URLField(blank=True, verbose_name='Ссылка на пост Instagram'),
        ),
    ]
