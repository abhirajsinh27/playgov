from app.api.v1.admin import router as admin_router
from app.api.v1.registrations import router as registrations_router


def _route_methods(router):
    return {
        (route.path, method)
        for route in router.routes
        for method in getattr(route, "methods", set())
    }


def test_legacy_admin_user_routes_are_removed():
    routes = _route_methods(admin_router)

    assert ("/admin/users", "GET") in routes
    assert ("/admin/users", "POST") not in routes
    assert ("/admin/users/{user_id}", "DELETE") not in routes
    assert ("/admin/users/{user_id}/role", "PATCH") not in routes


def test_replaced_registration_lists_are_removed_but_all_list_remains():
    routes = _route_methods(registrations_router)

    assert ("/registrations/pending", "GET") not in routes
    assert ("/registrations/members", "GET") not in routes
    assert ("/registrations/all", "GET") in routes
