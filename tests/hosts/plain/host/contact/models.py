from django.db import models
from wagtail.contrib.settings.models import BaseSiteSetting, register_setting


@register_setting
class Contact(BaseSiteSetting):
    phone = models.CharField(max_length=30)
