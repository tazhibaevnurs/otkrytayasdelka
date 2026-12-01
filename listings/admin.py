from django.contrib import admin
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils.html import format_html
from django.contrib import messages
from .models import CurrencyRate, Listing, ListingImage
from .upload_validation import (
    MAX_GALLERY_FILES_PER_REQUEST,
    validate_gallery_image_file,
)


class ListingImageInline(admin.TabularInline):
    model = ListingImage
    extra = 1
    fields = ('image', 'image_url', 'order')


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    readonly_fields = ('image_thumbnail', 'telegram_author', 'instagram_media_id', 'instagram_url')
    list_display = (
        'title',
        'address',
        'listing_type',
        'property_category',
        'object_kind',
        'is_land_plot',
        'price',
        'price_usd',
        'rooms',
        'area',
        'realtor_name',
        'realtor_phone',
        'is_published',
        'gallery_count',
        'bulk_upload_link',
        'telegram_author',
        'published_at',
        'created_at',
    )
    list_filter = ('is_published', 'listing_type', 'property_category', 'object_kind', 'is_land_plot', 'telegram_author')
    search_fields = ('title', 'address', 'realtor_name', 'realtor_phone')
    ordering = ('-published_at',)
    inlines = [ListingImageInline]

    def gallery_count(self, obj):
        count = obj.listingimage_set.count()
        return f'{count} фото'
    gallery_count.short_description = 'Галерея'

    def bulk_upload_link(self, obj):
        url = reverse('admin:listing-bulk-upload', args=[obj.pk])
        return format_html('<a href="{}" class="button">📎 Загрузить фото</a>', url)
    bulk_upload_link.short_description = 'Загрузка'

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                '<int:pk>/upload-gallery/',
                self.admin_site.admin_view(self.bulk_upload_view),
                name='listing-bulk-upload',
            ),
        ]
        return custom + urls

    def bulk_upload_view(self, request, pk):
        from django.template.response import TemplateResponse
        listing = get_object_or_404(Listing, pk=pk)

        if request.method == 'POST':
            files = request.FILES.getlist('images')[:MAX_GALLERY_FILES_PER_REQUEST]
            if len(request.FILES.getlist('images')) > MAX_GALLERY_FILES_PER_REQUEST:
                messages.warning(
                    request,
                    f'За один раз обработано не более {MAX_GALLERY_FILES_PER_REQUEST} файлов.',
                )
            if not files:
                messages.warning(request, 'Выберите хотя бы одно фото.')
            else:
                last_order = listing.listingimage_set.order_by('-order').values_list('order', flat=True).first() or 0
                created = 0
                errors = []
                for i, f in enumerate(files, start=1):
                    try:
                        validate_gallery_image_file(f)
                    except ValidationError as e:
                        msg = e.messages[0] if e.messages else str(e)
                        errors.append(f'{getattr(f, "name", "файл")}: {msg}')
                        continue
                    ListingImage.objects.create(listing=listing, image=f, order=last_order + i)
                    created += 1
                if errors:
                    for err in errors:
                        messages.error(request, err)
                if created:
                    messages.success(request, f'Загружено {created} фото.')
                elif not errors:
                    messages.warning(request, 'Не удалось сохранить файлы.')
                if created:
                    return redirect(reverse('admin:listings_listing_change', args=[pk]))

        context = {
            **self.admin_site.each_context(request),
            'listing': listing,
            'title': f'Загрузить фото: {listing.title}',
            'opts': self.model._meta,
        }
        return TemplateResponse(request, 'admin/listings/bulk_upload.html', context)


@admin.register(CurrencyRate)
class CurrencyRateAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'updated_at')

    def has_add_permission(self, request):
        return not CurrencyRate.objects.exists()
