# Who may change what in Backroom

For developers whose staff may see only some of the records. It assumes a `ModelAdmin` that works, and changes only `admin.py`.

`OwnedAdmin` is for a `ModelAdmin` where some people see only what's theirs. `owner_path` is the way from the
record to the user, and people with the permission in `sees_all` see everything.

It isn't a system for keeping customers apart. It limits the places in this table, and nothing else:

| Place | Limited? |
| --- | --- |
| The list, its search and its actions | Yes |
| The pages to change and delete a record, also by its address | Yes |
| A foreign key to a model whose own admin is an `OwnedAdmin`: what's offered and what's accepted | Yes |
| The suggestions of an autocomplete field for such a model | Yes |
| A foreign key to any other model | No |
| Many-to-many fields | No, see below |
| Foreign keys in an inline | Only if the inline is an `OwnedAdmin` too |
| Filters beside the list | No. A filter by a foreign key names every record of that model. Leave it out in `get_list_filter()` |
| Who owns a new record, and who may change the owner | No, see below |
| The website, Wagtail, your own views and commands | No |

The code here is from [a small site](../tests/courses_site/studios) that our tests run.

## The owner of a new record

Take the field away from people who may not choose, and fill it in yourself. A field that isn't in the form
can't be sent either, so this also keeps them from giving a record to somebody else:

`studios/admin.py`

```python
    def get_exclude(self, request, obj=None):
        return [] if self.may_see_all(request) else ["owner"]
```

`studios/admin.py`

```python
    def save_model(self, request, room, form, change):
        if not change and not self.may_see_all(request):
            room.owner = request.user
        super().save_model(request, room, form, change)
```

The [directory](../examples/directory/places/admin.py) does the same with `get_fieldsets()`. Its owners can't add
places, so there's nothing to fill in.

## Several people for one record

`owner_path` can go through a many-to-many field, so members of a school need nothing more:

`studios/admin.py`

```python
@admin.register(School)
class SchoolAdmin(SchoolRecords, admin.ModelAdmin):
    owner_path = "members"
```

`studios/admin.py`

```python
@admin.register(Workshop)
class WorkshopAdmin(SchoolRecords, admin.ModelAdmin):
    owner_path = "school__members"
    inlines = [SessionInline]
```

Someone in two schools can move a workshop from one to the other. If that's wrong, check it in the form. Use a
path that leads to each user once, or the list shows a record twice.

Members of a school can change `members` in that `SchoolAdmin` too. Take the field away if they shouldn't.

## Many-to-many fields and inlines

`studios/admin.py`

```python
    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "rooms":
            kwargs["queryset"] = self.admin_site._registry[Room].get_queryset(request)
        return super().formfield_for_manytomany(db_field, request, **kwargs)
```

`studios/admin.py`

```python
class SessionInline(SchoolRecords, admin.TabularInline):
    model = Session
    owner_path = "workshop__school__members"
    extra = 0
```

If staff link a record to something of another owner, its own owner can't save it any more: that choice isn't
theirs. Decide what should happen then, and test it.

## See that it works

Log in as somebody who owns one record. The list shows only that one. Then open the address of another record by hand, and send a
form with a field that you took away: neither may work. Write both as tests, because a missing limit doesn't show by itself.

## Next

[Who may do what](how-it-works.md#who-may-do-what) on the website and in Wagtail, which `OwnedAdmin` doesn't touch.
