"""Manual PFD button and cache regression audit."""

from audit_full_app import run_app, solve


app = run_app()
solve(app)
keys = [item.key for item in app.button if item.key and item.key.startswith("pfd_btn_")]
assert keys, "No PFD buttons found"

for key in keys:
    app.button(key=key).click().run()
    cache = app.session_state["pfd_cache"]
    stem = key.removeprefix("pfd_btn_")
    error = cache.get(f"{stem}_error")
    assert error is None, f"{key}: {error}"
    image = cache.get(f"{stem}_png")
    assert image is not None and len(image) > 1_000, f"{key}: no PNG"
    assert not app.exception, f"{key}: {app.exception}"
    print(f"{key}: {len(image):,} bytes")
    if key != "pfd_btn_pan_floor":
        cache.pop(f"{stem}_png")

cache = app.session_state["pfd_cache"]
original = cache["pan_floor_png"]
app.number_input(key="syrup_brix").set_value(67.0)
app.run()
assert app.session_state["pfd_cache"]["pan_floor_png"] == original
solve(app)
assert app.session_state["pfd_cache"]["pan_floor_png"] == original
app.button(key="pfd_btn_pan_floor").click().run()
assert app.session_state["pfd_cache"]["pan_floor_png"] != original
print(f"PFD cache: unchanged through input edit and solve, refreshed on click; {len(keys)} buttons passed")
