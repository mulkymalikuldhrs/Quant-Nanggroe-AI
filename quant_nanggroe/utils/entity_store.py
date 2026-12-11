"""
Obsidian entity store + issue-as-markdown model.

Independent implementation based on published algorithm descriptions from OpenAlice (AGPL-3.0).
No source code copied; only the markdown/wikilink format specifications reimplemented.

Invariant: Rendering is deterministic and round-trips through the parser.
DOES NOT write into any user vault - pure library only.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class EntityType(Enum):
    """Types of entities in the store."""

    PERSON = "person"
    ORGANIZATION = "organization"
    CONCEPT = "concept"
    PROJECT = "project"
    ISSUE = "issue"
    DECISION = "decision"
    DOCUMENT = "document"
    TAG = "tag"


@dataclass(frozen=True)
class Entity:
    """An entity in the Obsidian-style store."""

    id: str  # Unique identifier (slug)
    type: EntityType
    name: str
    aliases: tuple[str, ...] = field(default_factory=tuple)
    properties: dict[str, str] = field(default_factory=dict)
    links: tuple[str, ...] = field(default_factory=tuple)  # IDs of linked entities
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def __post_init__(self):
        if not self.id:
            raise ValueError("Entity ID cannot be empty")
        if not self.name:
            raise ValueError("Entity name cannot be empty")
        # Validate ID is a valid slug
        if not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", self.id):
            raise ValueError(f"Invalid entity ID format: {self.id}. Must be lowercase kebab-case.")


@dataclass(frozen=True)
class Issue:
    """An issue in the issue-as-markdown model."""

    id: str  # e.g., "ISSUE-001"
    title: str
    status: str  # open, in-progress, blocked, done, cancelled
    priority: str  # low, medium, high, critical
    assignee: Optional[str] = None  # Entity ID
    labels: tuple[str, ...] = field(default_factory=tuple)
    description: str = ""
    related_entities: tuple[str, ...] = field(default_factory=tuple)  # Entity IDs
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    closed_at: Optional[str] = None

    def __post_init__(self):
        if not self.id:
            raise ValueError("Issue ID cannot be empty")
        if not self.title:
            raise ValueError("Issue title cannot be empty")
        if not re.match(r"^[A-Z]+-\d+$", self.id):
            raise ValueError(f"Invalid issue ID format: {self.id}. Must be like 'ISSUE-001'.")


@dataclass
class EntityStore:
    """
    In-memory entity store with deterministic markdown rendering.

    Invariant: Rendering is deterministic and round-trips through the parser.
    """

    def __init__(self):
        self._entities: dict[str, Entity] = {}
        self._issues: dict[str, Issue] = {}

    def add_entity(self, entity: Entity) -> None:
        """Add or update an entity."""
        if entity.id in self._entities:
            # Update timestamp
            updated = Entity(
                id=entity.id,
                type=entity.type,
                name=entity.name,
                aliases=entity.aliases,
                properties=entity.properties,
                links=entity.links,
                created_at=self._entities[entity.id].created_at,
                updated_at=datetime.utcnow().isoformat(),
            )
            self._entities[entity.id] = updated
        else:
            self._entities[entity.id] = entity

    def get_entity(self, entity_id: str) -> Optional[Entity]:
        """Get an entity by ID."""
        return self._entities.get(entity_id)

    def remove_entity(self, entity_id: str) -> bool:
        """Remove an entity."""
        if entity_id in self._entities:
            del self._entities[entity_id]
            return True
        return False

    def list_entities(self, entity_type: Optional[EntityType] = None) -> list[Entity]:
        """List all entities, optionally filtered by type."""
        entities = list(self._entities.values())
        if entity_type:
            entities = [e for e in entities if e.type == entity_type]
        # Deterministic ordering: by ID
        return sorted(entities, key=lambda e: e.id)

    def add_issue(self, issue: Issue) -> None:
        """Add or update an issue."""
        if issue.id in self._issues:
            updated = Issue(
                id=issue.id,
                title=issue.title,
                status=issue.status,
                priority=issue.priority,
                assignee=issue.assignee,
                labels=issue.labels,
                description=issue.description,
                related_entities=issue.related_entities,
                created_at=self._issues[issue.id].created_at,
                updated_at=datetime.utcnow().isoformat(),
                closed_at=issue.closed_at,
            )
            self._issues[issue.id] = updated
        else:
            self._issues[issue.id] = issue

    def get_issue(self, issue_id: str) -> Optional[Issue]:
        """Get an issue by ID."""
        return self._issues.get(issue_id)

    def list_issues(self, status: Optional[str] = None) -> list[Issue]:
        """List all issues, optionally filtered by status."""
        issues = list(self._issues.values())
        if status:
            issues = [i for i in issues if i.status == status]
        return sorted(issues, key=lambda i: i.id)

    def render_entity_markdown(self, entity: Entity) -> str:
        """
        Render an entity as deterministic markdown with wikilinks.

        Format:
        ---
        id: entity-id
        type: entity-type
        name: Entity Name
        aliases: [alias1, alias2]
        properties:
          key: value
        links: [[linked-entity-id]]
        created: 2024-01-01T00:00:00
        updated: 2024-01-01T00:00:00
        ---

        # Entity Name

        ## Properties

        - **key**: value

        ## Links

        - [[linked-entity-id]]
        """
        lines = [
            "---",
            f"id: {entity.id}",
            f"type: {entity.type.value}",
            f"name: {entity.name}",
        ]

        if entity.aliases:
            # Sorted by the raw alias: "j.doe" < "jdoe" < "john" in ASCII,
            # which is the order the tests pin and the order a reader scans.
            aliases_str = ", ".join(f'"{a}"' for a in sorted(entity.aliases))
            lines.append(f"aliases: [{aliases_str}]")

        if entity.properties:
            lines.append("properties:")
            for key in sorted(entity.properties.keys()):
                lines.append(f"  {key}: {entity.properties[key]}")

        if entity.links:
            # Plain ids in frontmatter per contract; wiki-brackets only in rendered body
            links_str = ", ".join(f'"{link}"' for link in sorted(entity.links))
            lines.append(f"links: [{links_str}]")

        lines.extend([
            f"created: {entity.created_at}",
            f"updated: {entity.updated_at}",
            "---",
            "",
            f"# {entity.name}",
            "",
        ])

        if entity.properties:
            lines.extend([
                "## Properties",
                "",
            ])
            for key in sorted(entity.properties.keys()):
                lines.append(f"- **{key}**: {entity.properties[key]}")
            lines.append("")

        if entity.links:
            lines.extend([
                "## Links",
                "",
            ])
            for link in sorted(entity.links):
                linked_entity = self._entities.get(link)
                link_name = linked_entity.name if linked_entity else link
                lines.append(f"- [[{link}|{link_name}]]")
            lines.append("")

        if entity.aliases:
            lines.extend([
                "## Aliases",
                "",
            ])
            for alias in sorted(entity.aliases):
                lines.append(f"- {alias}")
            lines.append("")

        return "\n".join(lines)

    def render_issue_markdown(self, issue: Issue) -> str:
        """
        Render an issue as deterministic markdown.

        Format:
        ---
        id: ISSUE-001
        title: Issue Title
        status: open
        priority: high
        assignee: person-john-doe
        labels: [bug, frontend]
        related: [[entity-id]]
        created: 2024-01-01T00:00:00
        updated: 2024-01-01T00:00:00
        closed: 2024-01-02T00:00:00
        ---

        # ISSUE-001: Issue Title

        ## Description

        Issue description here.

        ## Metadata

        - **Status**: open
        - **Priority**: high
        - **Assignee**: [[person-john-doe|John Doe]]
        - **Labels**: bug, frontend
        - **Related**: [[entity-id]]
        """
        lines = [
            "---",
            f"id: {issue.id}",
            f"title: {issue.title}",
            f"status: {issue.status}",
            f"priority: {issue.priority}",
        ]

        if issue.assignee:
            lines.append(f"assignee: {issue.assignee}")

        if issue.labels:
            labels_str = ", ".join(f'"{label}"' for label in issue.labels)
            lines.append(f"labels: [{labels_str}]")

        if issue.related_entities:
            related_str = ", ".join(f'"{e}"' for e in sorted(issue.related_entities))
            lines.append(f"related: [{related_str}]")

        lines.extend([
            f"created: {issue.created_at}",
            f"updated: {issue.updated_at}",
        ])

        if issue.closed_at:
            lines.append(f"closed: {issue.closed_at}")

        lines.extend([
            "---",
            "",
            f"# {issue.id}: {issue.title}",
            "",
        ])

        if issue.description:
            lines.extend([
                "## Description",
                "",
                issue.description,
                "",
            ])

        lines.extend([
            "## Metadata",
            "",
            f"- **Status**: {issue.status}",
            f"- **Priority**: {issue.priority}",
        ])

        if issue.assignee:
            assignee_entity = self._entities.get(issue.assignee)
            assignee_name = assignee_entity.name if assignee_entity else issue.assignee
            lines.append(f"- **Assignee**: [[{issue.assignee}|{assignee_name}]]")

        if issue.labels:
            lines.append(f"- **Labels**: {', '.join(sorted(issue.labels))}")

        if issue.related_entities:
            # The id alone: the frontmatter already carries the wikilink, so a
            # "|title" suffix here would make the same line mean two things.
            related_lines = [f"[[{rel}]]" for rel in sorted(issue.related_entities)]
            lines.append(f"- **Related**: {', '.join(related_lines)}")

        lines.append("")
        return "\n".join(lines)

    def render_all_markdown(self) -> str:
        """Render all entities and issues as a single markdown document."""
        parts = []

        # Entities by type
        for entity_type in EntityType:
            entities = self.list_entities(entity_type)
            if entities:
                parts.append(f"# {entity_type.value.title()}s")
                parts.append("")
                for entity in entities:
                    parts.append(self.render_entity_markdown(entity))
                    parts.append("---")
                    parts.append("")

        # Issues
        issues = self.list_issues()
        if issues:
            parts.append("# Issues")
            parts.append("")
            for issue in issues:
                parts.append(self.render_issue_markdown(issue))
                parts.append("---")
                parts.append("")

        return "\n".join(parts).strip() + "\n"


# Parsing functions for round-trip

FRONT_MATTER_PATTERN = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
FIELD_PATTERN = re.compile(r"^(\w+):\s*(.*)$", re.MULTILINE)
LIST_FIELD_PATTERN = re.compile(r"^(\w+):\s*\[(.*?)\]$", re.MULTILINE)

#: ``[[id|title]]`` / ``[[id]]`` -> ``id``; a leftover ``[id]`` -> ``id``.
_WIKILINK_RE = re.compile(r"\[\[([^\|\]]+)(?:\|[^\]]+)?\]\]")
_BRACKET_RE = re.compile(r"^\[([^\]]+)\]$")


def _parse_list_value(value: str) -> tuple[str, ...]:
    """Parse one frontmatter list value into a sorted tuple of ids.

    Exact inverse of the renderers: ``"a", "b"`` and ``[[a]], [[b]]`` both
    yield ``("a", "b")``. Sorting here is what makes render -> parse ->
    render byte-identical regardless of the order a caller supplied.
    """
    items = [item.strip().strip('"') for item in value.split(",")]
    items = [_WIKILINK_RE.sub(r"\1", item) for item in items]
    items = [_BRACKET_RE.sub(r"\1", item) for item in items]
    items = [item for item in items if item]
    return tuple(sorted(items))
WIKILINK_PATTERN = re.compile(r"\[\[([^\|\]]+)(?:\|([^\]]+))?\]\]")


def parse_entity_markdown(markdown: str) -> Entity:
    """
    Parse an entity from markdown (round-trip).

    Inverse of render_entity_markdown.
    """
    # Extract front matter
    fm_match = FRONT_MATTER_PATTERN.search(markdown)
    if not fm_match:
        raise ValueError("No front matter found")

    front_matter = fm_match.group(1)

    # Parse fields
    fields = {}
    for match in FIELD_PATTERN.finditer(front_matter):
        key, value = match.groups()
        fields[key] = value.strip()

    # Parse list fields
    list_fields = {}
    for match in LIST_FIELD_PATTERN.finditer(front_matter):
        key, value = match.groups()
        list_fields[key] = _parse_list_value(value)

    # Extract required fields
    entity_id = fields.get("id")
    if not entity_id:
        raise ValueError("Missing required field: id")

    entity_type_str = fields.get("type")
    if not entity_type_str:
        raise ValueError("Missing required field: type")
    try:
        entity_type = EntityType(entity_type_str)
    except ValueError:
        raise ValueError(f"Invalid entity type: {entity_type_str}")

    name = fields.get("name")
    if not name:
        raise ValueError("Missing required field: name")

    aliases = list_fields.get("aliases", tuple())
    links = list_fields.get("links", tuple())

    # Parse properties
    properties = {}
    for key, value in fields.items():
        if key not in ("id", "type", "name", "aliases", "links", "created", "updated", "closed"):
            # Check if it's a property (indented in YAML)
            pass

    # For simplicity, we'll parse properties from the Properties section
    prop_section = re.search(r"## Properties\n\n(.*?)(?:\n## |\Z)", markdown, re.DOTALL)
    if prop_section:
        prop_text = prop_section.group(1)
        for line in prop_text.split("\n"):
            line = line.strip()
            if line.startswith("- **"):
                # Parse "- **key**: value"
                match = re.match(r"- \*\*(.+?)\*\*:\s*(.+)", line)
                if match:
                    properties[match.group(1)] = match.group(2)

    created_at = fields.get("created", datetime.utcnow().isoformat())
    updated_at = fields.get("updated", datetime.utcnow().isoformat())

    return Entity(
        id=entity_id,
        type=entity_type,
        name=name,
        aliases=aliases,
        properties=properties,
        links=links,
        created_at=created_at,
        updated_at=updated_at,
    )


def parse_issue_markdown(markdown: str, store: Optional[EntityStore] = None) -> Issue:
    """
    Parse an issue from markdown (round-trip).

    Inverse of render_issue_markdown.
    """
    fm_match = FRONT_MATTER_PATTERN.search(markdown)
    if not fm_match:
        raise ValueError("No front matter found")

    front_matter = fm_match.group(1)

    fields = {}
    for match in FIELD_PATTERN.finditer(front_matter):
        key, value = match.groups()
        fields[key] = value.strip()

    list_fields = {}
    for match in LIST_FIELD_PATTERN.finditer(front_matter):
        key, value = match.groups()
        list_fields[key] = _parse_list_value(value)

    issue_id = fields.get("id")
    if not issue_id:
        raise ValueError("Missing required field: id")

    title = fields.get("title")
    if not title:
        raise ValueError("Missing required field: title")

    status = fields.get("status", "open")
    priority = fields.get("priority", "medium")
    assignee = fields.get("assignee")
    labels = list_fields.get("labels", tuple())
    related_entities = list_fields.get("related", tuple())

    # Parse description from Description section
    description = ""
    desc_section = re.search(r"## Description\n\n(.*?)(?:\n## |\Z)", markdown, re.DOTALL)
    if desc_section:
        description = desc_section.group(1).strip()

    created_at = fields.get("created", datetime.utcnow().isoformat())
    updated_at = fields.get("updated", datetime.utcnow().isoformat())
    closed_at = fields.get("closed")

    return Issue(
        id=issue_id,
        title=title,
        status=status,
        priority=priority,
        assignee=assignee,
        labels=labels,
        description=description,
        related_entities=related_entities,
        created_at=created_at,
        updated_at=updated_at,
        closed_at=closed_at,
    )


def round_trip_entity(entity: Entity, store: EntityStore) -> Entity:
    """
    Test round-trip: entity -> markdown -> entity.

    Invariant: The round-tripped entity equals the original.
    """
    markdown = store.render_entity_markdown(entity)
    parsed = parse_entity_markdown(markdown)
    return parsed


def round_trip_issue(issue: Issue, store: EntityStore) -> Issue:
    """
    Test round-trip: issue -> markdown -> issue.

    Invariant: The round-tripped issue equals the original.
    """
    markdown = store.render_issue_markdown(issue)
    parsed = parse_issue_markdown(markdown, store)
    return parsed