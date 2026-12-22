from atlas.actions.registry import ToolRegistry


def test_registry_executes_safe_and_guards_destructive() -> None:
    reg = ToolRegistry()
    reg.register(
        name="greet",
        description="Say hello",
        parameters={"type": "object", "properties": {"who": {"type": "string"}}, "required": ["who"]},
        handler=lambda who: f"Hello {who}",
        requires_confirmation=False,
    )
    reg.register(
        name="danger",
        description="Needs confirm",
        parameters={"type": "object", "properties": {}},
        handler=lambda: "EXECUTED",
        requires_confirmation=True,
    )

    assert len(reg.schemas()) == 2
    assert reg.execute("greet", {"who": "Atlas"}) == "Hello Atlas"
    assert "declined" in reg.execute("danger", {}, confirm_destructive=True, confirm_cb=lambda n, a: False)
    assert reg.execute("danger", {}, confirm_destructive=True, confirm_cb=lambda n, a: True) == "EXECUTED"
