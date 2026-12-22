from django.contrib.admin.apps import AdminConfig


class DonVieAdminConfig(AdminConfig):
    """Remplace le site d'administration standard par celui de DonVie."""
    default_site = 'config.admin_site.DonVieAdminSite'