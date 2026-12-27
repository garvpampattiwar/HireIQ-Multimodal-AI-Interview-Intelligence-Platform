from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import Rubric
from app.schemas.schemas import RubricDefinition


def parse_rubric_yaml(yaml_content: str) -> RubricDefinition:
    """Parse and strictly validate external YAML rubric content."""
    raw = yaml.safe_load(yaml_content)
    if not isinstance(raw, dict):
        raise ValueError("Rubric YAML must parse to a mapping/object")
    return RubricDefinition.model_validate(raw)


def definition_to_yaml(definition: RubricDefinition) -> str:
    data = definition.model_dump(mode="json")
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=False)


def render_criteria_for_prompt(criteria: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for idx, c in enumerate(criteria, start=1):
        lines.append(
            f"{idx}. key={c['key']} | name={c['name']} | weight={c['weight']:.2f}\n"
            f"   description: {c['description']}\n"
            f"   strong_example (score ~5): {c['strong_example']}\n"
            f"   weak_example (score ~1): {c['weak_example']}"
        )
    return "\n".join(lines)


def write_rubric_yaml_file(slug: str, yaml_content: str) -> Path:
    settings = get_settings()
    rubrics_dir = Path(settings.rubrics_dir)
    rubrics_dir.mkdir(parents=True, exist_ok=True)
    # Prevent path traversal
    safe_name = Path(slug).name
    target = rubrics_dir / f"{safe_name}.yaml"
    target.write_text(yaml_content, encoding="utf-8")
    return target


def sync_rubrics_from_disk(db: Session) -> list[Rubric]:
    """Load all *.yaml rubric files from RUBRICS_DIR into DB if missing or version-bumped."""
    settings = get_settings()
    rubrics_dir = Path(settings.rubrics_dir)
    if not rubrics_dir.exists():
        return []

    synced: list[Rubric] = []
    for path in sorted(rubrics_dir.glob("*.yaml")):
        raw_yaml = path.read_text(encoding="utf-8")
        defn = parse_rubric_yaml(raw_yaml)
        existing = (
            db.query(Rubric)
            .filter(Rubric.slug == defn.slug, Rubric.version == defn.version)
            .first()
        )
        if existing is None:
            record = Rubric(
                slug=defn.slug,
                name=defn.name,
                question_type=defn.question_type,
                version=defn.version,
                description=defn.description,
                yaml_content=raw_yaml,
                criteria_json=[c.model_dump(mode="json") for c in defn.criteria],
                thresholds_json=defn.thresholds.model_dump(mode="json"),
                is_active=True,
            )
            db.add(record)
            db.flush()
            synced.append(record)
        else:
            synced.append(existing)
    db.commit()
    return synced
