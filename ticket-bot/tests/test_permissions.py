from __future__ import annotations

from types import SimpleNamespace

from utils.permissions import is_admin, is_staff


def test_staff_and_admin_roles_are_enforced():
    config = SimpleNamespace(support_role_ids=(10,), administrator_role_ids=(20,))
    regular_member = SimpleNamespace(roles=[SimpleNamespace(id=30)], guild_permissions=SimpleNamespace(administrator=False, manage_guild=False))
    support_member = SimpleNamespace(roles=[SimpleNamespace(id=10)], guild_permissions=SimpleNamespace(administrator=False, manage_guild=False))
    admin_member = SimpleNamespace(roles=[SimpleNamespace(id=20)], guild_permissions=SimpleNamespace(administrator=False, manage_guild=False))

    assert not is_staff(regular_member, config)
    assert is_staff(support_member, config)
    assert is_staff(admin_member, config)
    assert is_admin(admin_member, config)
    assert not is_admin(support_member, config)
