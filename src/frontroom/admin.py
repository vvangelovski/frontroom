class OwnedAdmin:
    """
    A mixin for a ``ModelAdmin`` where some people see only what's theirs. ``owner_path`` is the way
    to the user. Those with ``sees_all`` see everything.

    It limits lists, pages and foreign keys to a model with an ``OwnedAdmin`` of its own. It doesn't
    limit many-to-many fields, filters beside the list, or who owns a new record: docs/owners.md in
    the repository has those.
    """

    owner_path = "owner"
    sees_all = ""  # A permission, such as "places.publish_place".

    def may_see_all(self, request):
        return request.user.has_perm(self.sees_all)

    def get_queryset(self, request):
        found = super().get_queryset(request)
        if self.may_see_all(request):
            return found
        return found.filter(**{self.owner_path: request.user})

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Not only what's offered: this also refuses the number of somebody else's object.
        related = self.admin_site._registry.get(db_field.remote_field.model)
        if isinstance(related, OwnedAdmin):
            kwargs["queryset"] = related.get_queryset(request)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
