# Python 3.13 Type Annotation Conventions

This project declares `requires-python = ">=3.13"` in `pyproject.toml`.
All type annotations **must** use native Python 3.13 syntax. No backcompat shims are needed or permitted.

---

## 1. Prohibited — Never Use These Forms

| Prohibited | Required replacement |
|:-----------|:---------------------|
| `Optional[X]` | `X \| None` |
| `Union[X, Y]` | `X \| Y` |
| `List[X]` | `list[X]` |
| `Dict[K, V]` | `dict[K, V]` |
| `Tuple[X, ...]` | `tuple[X, ...]` |
| `Set[X]` | `set[X]` |
| `FrozenSet[X]` | `frozenset[X]` |
| `Type[X]` | `type[X]` |

Importing `Optional`, `Union`, `List`, `Dict`, `Set`, `FrozenSet`, or `Type` from `typing`
for use in annotations is **prohibited**.

`typing` imports are only permitted for **non-annotation** runtime use:
`TypeVar`, `Protocol`, `overload`, `cast`, `get_type_hints`, `Annotated`, `Literal`, `Self`, etc.

```python
# ✅ Correct
def process(items: list[str], config: dict[str, int]) -> str | None: ...
field: str | None = None
results: list[dict[str, str]] = []

# ❌ Wrong
from typing import List, Optional, Dict
def process(items: List[str], config: Dict[str, int]) -> Optional[str]: ...
```

---

## 2. `from __future__ import annotations` Is Prohibited

**Never add `from __future__ import annotations` to any file unless it is the only possible solution.**

On Python 3.13 this import is almost never needed. It exists to backport PEP 563 deferred
annotation evaluation to older Python versions. On 3.13 it adds risk with zero benefit —
it changes runtime behaviour by turning all annotations into strings (lazy), which **breaks**
Pydantic, FastAPI, and any library that calls `get_type_hints()` at runtime.

### Alternatives — use these instead

| Scenario | Solution |
|:---------|:---------|
| Self-referential return type | `typing.Self` (Python 3.11+) |
| Self-referential return type | Quoted string `"ClassName"` |
| Forward reference to another class | Import the class and use it directly |
| Cross-module circular import | Use `TYPE_CHECKING` guard |

```python
# ✅ Preferred — typing.Self
from typing import Self
class Node:
    def clone(self) -> Self: ...

# ✅ Also fine — quoted string
class Node:
    def clone(self) -> "Node": ...

# ❌ Never — breaks Pydantic / FastAPI runtime introspection
from __future__ import annotations
```

**Prohibited actions:**
- Adding it as a "just in case" or "best practice" import
- Adding it because a linter or code template suggested it
- Adding it to silence a `NameError` in an annotation — fix the import or use a quoted string
- Adding it to test files

---

## 3. Pydantic Fields Must Match Their Default's Actual Type

When a Pydantic field's default value comes from a settings variable, the annotation
**must** reflect what that variable can actually return at runtime.

```python
# settings.py — returns str | None when env var is absent
RSS_FEED_URL: str | None = os.environ.get("MANILA_TRAFFIC_RSS_FEED_URL")

# ❌ Wrong — annotation claims str but default can be None → ValidationError at startup
class MyConfig(BaseModel):
    feed_url: str = Field(default=RSS_FEED_URL)

# ✅ Correct — annotation is honest about what the settings layer provides
class MyConfig(BaseModel):
    feed_url: str | None = Field(default=RSS_FEED_URL)
```

**Rule:** If a settings constant is typed `str | None`, every Pydantic field that consumes
it **must** also be `str | None`. Never narrow the annotation to `str` and rely on the
caller having set the env var — Pydantic validates at instantiation time and raises
`ValidationError` if `None` is passed to a `str` field.

---

## 4. Consistency Within a File and Inheritance Hierarchy

All models in the same file and all classes in an inheritance chain must use a single,
consistent annotation style. Mixing `Optional[str]` in a base class with `str | None`
in a subclass is prohibited — it signals an incomplete migration and confuses static
analysis tooling.

Before committing any model change, verify the entire class hierarchy is consistent.

---

## 5. Ruff Enforcement

The `UP` (pyupgrade) rule set is enabled in `pyproject.toml` and catches these violations automatically:

| Ruff rule | What it catches |
|:----------|:----------------|
| `UP006` | `List` → `list`, `Dict` → `dict`, etc. |
| `UP007` | `Union[X, Y]` → `X \| Y` |
| `UP035` | Deprecated `typing` imports |
| `UP045` | `Optional[X]` → `X \| None` |

Run `uv run ruff check app/` before every commit. Fix all `UP` violations — do not add
`# noqa` suppressions for annotation issues.
