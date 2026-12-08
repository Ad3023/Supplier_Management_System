from django.conf import settings

if settings.CLOUDINARY_URL:
    from cloudinary_storage.storage import MediaCloudinaryStorage

    class ProductImageStorage(MediaCloudinaryStorage):
        pass
else:
    from django.core.files.storage import FileSystemStorage

    class ProductImageStorage(FileSystemStorage):
        pass
