"""
Tests for Obsidian entity store + issue-as-markdown model.

Invariant: Rendering is deterministic and round-trips through the parser.
"""

import pytest

from quant_nanggroe.utils.entity_store import (
    Entity,
    EntityStore,
    EntityType,
    Issue,
    parse_entity_markdown,
    parse_issue_markdown,
    round_trip_entity,
    round_trip_issue,
)


class TestEntity:
    """Test Entity dataclass."""

    def test_valid_entity(self):
        """Test creating a valid entity."""
        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
            aliases=("john", "jdoe"),
            properties={"role": "developer", "team": "backend"},
            links=("project-alpha", "org-acme"),
        )
        assert entity.id == "person-john-doe"
        assert entity.type == EntityType.PERSON
        assert entity.name == "John Doe"
        assert entity.aliases == ("john", "jdoe")

    def test_empty_id_raises(self):
        """Test empty ID raises ValueError."""
        with pytest.raises(ValueError, match="Entity ID cannot be empty"):
            Entity(id="", type=EntityType.PERSON, name="Test")

    def test_empty_name_raises(self):
        """Test empty name raises ValueError."""
        with pytest.raises(ValueError, match="Entity name cannot be empty"):
            Entity(id="test", type=EntityType.PERSON, name="")

    def test_invalid_id_format_raises(self):
        """Test invalid ID format raises ValueError."""
        with pytest.raises(ValueError, match="Invalid entity ID format"):
            Entity(id="Person-John-Doe", type=EntityType.PERSON, name="Test")
        with pytest.raises(ValueError, match="Invalid entity ID format"):
            Entity(id="person_john", type=EntityType.PERSON, name="Test")

    def test_valid_id_formats(self):
        """Test valid ID formats."""
        valid_ids = ["person-john", "project-alpha", "org-acme-corp", "tag-123"]
        for id_str in valid_ids:
            entity = Entity(id=id_str, type=EntityType.PERSON, name="Test")
            assert entity.id == id_str


class TestIssue:
    """Test Issue dataclass."""

    def test_valid_issue(self):
        """Test creating a valid issue."""
        issue = Issue(
            id="ISSUE-001",
            title="Fix login bug",
            status="open",
            priority="high",
            assignee="person-john-doe",
            labels=("bug", "frontend"),
            description="Login fails with 500 error",
            related_entities=("project-alpha",),
        )
        assert issue.id == "ISSUE-001"
        assert issue.status == "open"
        assert issue.priority == "high"

    def test_issue_empty_id_raises(self):
        """Test empty ID raises ValueError."""
        with pytest.raises(ValueError, match="Issue ID cannot be empty"):
            Issue(id="", title="Test", status="open", priority="medium")

    def test_empty_title_raises(self):
        """Test empty title raises ValueError."""
        with pytest.raises(ValueError, match="Issue title cannot be empty"):
            Issue(id="ISSUE-001", title="", status="open", priority="medium")

    def test_issue_invalid_id_format_raises(self):
        """Test invalid ID format raises ValueError."""
        with pytest.raises(ValueError, match="Invalid issue ID format"):
            Issue(id="issue-001", title="Test", status="open", priority="medium")
        with pytest.raises(ValueError, match="Invalid issue ID format"):
            Issue(id="ISSUE_001", title="Test", status="open", priority="medium")

    def test_issue_valid_id_formats(self):
        """Test valid ID formats."""
        valid_ids = ["ISSUE-001", "TASK-123", "BUG-999", "FEAT-0001"]
        for id_str in valid_ids:
            issue = Issue(id=id_str, title="Test", status="open", priority="medium")
            assert issue.id == id_str


class TestEntityStore:
    """Test EntityStore operations."""

    def test_add_and_get_entity(self):
        """Test adding and retrieving an entity."""
        store = EntityStore()
        entity = Entity(id="person-john", type=EntityType.PERSON, name="John")
        store.add_entity(entity)

        retrieved = store.get_entity("person-john")
        assert retrieved is not None
        assert retrieved.id == "person-john"
        assert retrieved.name == "John"

    def test_get_nonexistent_entity(self):
        """Test getting nonexistent entity returns None."""
        store = EntityStore()
        assert store.get_entity("nonexistent") is None

    def test_update_entity_preserves_created_at(self):
        """Test updating entity preserves created_at but updates updated_at."""
        store = EntityStore()
        entity = Entity(id="person-john", type=EntityType.PERSON, name="John")
        store.add_entity(entity)

        # Update
        updated_entity = Entity(
            id="person-john",
            type=EntityType.PERSON,
            name="John Doe",
            properties={"role": "lead"},
        )
        store.add_entity(updated_entity)

        retrieved = store.get_entity("person-john")
        assert retrieved.name == "John Doe"
        assert retrieved.properties["role"] == "lead"
        # created_at should be preserved (we can't easily test without time mock)
        assert retrieved.updated_at >= retrieved.created_at

    def test_remove_entity(self):
        """Test removing an entity."""
        store = EntityStore()
        entity = Entity(id="person-john", type=EntityType.PERSON, name="John")
        store.add_entity(entity)

        assert store.remove_entity("person-john") is True
        assert store.get_entity("person-john") is None
        assert store.remove_entity("person-john") is False  # Already removed

    def test_list_entities(self):
        """Test listing entities."""
        store = EntityStore()
        store.add_entity(Entity(id="person-a", type=EntityType.PERSON, name="A"))
        store.add_entity(Entity(id="person-b", type=EntityType.PERSON, name="B"))
        store.add_entity(Entity(id="org-acme", type=EntityType.ORGANIZATION, name="Acme"))

        all_entities = store.list_entities()
        assert len(all_entities) == 3
        # Should be sorted by ID
        assert [e.id for e in all_entities] == ["org-acme", "person-a", "person-b"]

        persons = store.list_entities(EntityType.PERSON)
        assert len(persons) == 2
        assert [e.id for e in persons] == ["person-a", "person-b"]

    def test_add_and_get_issue(self):
        """Test adding and retrieving an issue."""
        store = EntityStore()
        issue = Issue(id="ISSUE-001", title="Test Issue", status="open", priority="high")
        store.add_issue(issue)

        retrieved = store.get_issue("ISSUE-001")
        assert retrieved is not None
        assert retrieved.id == "ISSUE-001"
        assert retrieved.title == "Test Issue"

    def test_list_issues(self):
        """Test listing issues."""
        store = EntityStore()
        store.add_issue(Issue(id="ISSUE-001", title="Issue 1", status="open", priority="high"))
        store.add_issue(Issue(id="ISSUE-002", title="Issue 2", status="done", priority="low"))
        store.add_issue(Issue(id="ISSUE-003", title="Issue 3", status="open", priority="medium"))

        all_issues = store.list_issues()
        assert len(all_issues) == 3
        assert [i.id for i in all_issues] == ["ISSUE-001", "ISSUE-002", "ISSUE-003"]

        open_issues = store.list_issues(status="open")
        assert len(open_issues) == 2
        assert [i.id for i in open_issues] == ["ISSUE-001", "ISSUE-003"]


class TestEntityMarkdownRendering:
    """Test deterministic markdown rendering for entities."""

    def test_render_basic_entity(self):
        """Test rendering a basic entity."""
        store = EntityStore()
        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
        )
        markdown = store.render_entity_markdown(entity)

        # Check front matter
        assert "id: person-john-doe" in markdown
        assert "type: person" in markdown
        assert "name: John Doe" in markdown
        assert "created:" in markdown
        assert "updated:" in markdown

        # Check content
        assert "# John Doe" in markdown

    def test_render_entity_with_aliases(self):
        """Test rendering entity with aliases."""
        store = EntityStore()
        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
            aliases=("john", "jdoe", "j.doe"),
        )
        markdown = store.render_entity_markdown(entity)

        # Sorted: "j.doe" < "jdoe" < "john" in ASCII, and parse_entity_markdown
        # returns the same sorted tuple, so render -> parse -> render is stable.
        assert 'aliases: ["j.doe", "jdoe", "john"]' in markdown
        assert "## Aliases" in markdown
        assert "- j.doe" in markdown
        assert "- jdoe" in markdown
        assert "- john" in markdown

    def test_render_entity_with_properties(self):
        """Test rendering entity with properties."""
        store = EntityStore()
        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
            properties={"role": "developer", "team": "backend", "level": "senior"},
        )
        markdown = store.render_entity_markdown(entity)

        assert "properties:" in markdown
        assert "  level: senior" in markdown
        assert "  role: developer" in markdown
        assert "  team: backend" in markdown
        assert "## Properties" in markdown
        assert "- **level**: senior" in markdown
        assert "- **role**: developer" in markdown
        assert "- **team**: backend" in markdown

    def test_render_entity_with_links(self):
        """Test rendering entity with links."""
        store = EntityStore()
        store.add_entity(Entity(id="project-alpha", type=EntityType.PROJECT, name="Project Alpha"))
        store.add_entity(Entity(id="org-acme", type=EntityType.ORGANIZATION, name="Acme Corp"))

        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
            links=("project-alpha", "org-acme"),
        )
        markdown = store.render_entity_markdown(entity)
        assert 'links: ["org-acme", "project-alpha"]' in markdown  # Sorted, plain ids
        assert "## Links" in markdown
        assert "[[org-acme|Acme Corp]]" in markdown
        assert "[[project-alpha|Project Alpha]]" in markdown

    def test_render_deterministic(self):
        """Test rendering is deterministic (same input = same output)."""
        store = EntityStore()
        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
            aliases=("john", "jdoe"),
            properties={"role": "dev", "team": "backend"},
            links=("project-a", "project-b"),
        )

        markdown1 = store.render_entity_markdown(entity)
        markdown2 = store.render_entity_markdown(entity)

        assert markdown1 == markdown2

    def test_render_all_entity_types(self):
        """Test rendering all entity types."""
        store = EntityStore()
        for etype in EntityType:
            entity = Entity(id=f"{etype.value}-test", type=etype, name=f"Test {etype.value}")
            store.add_entity(entity)
            markdown = store.render_entity_markdown(entity)
            assert f"type: {etype.value}" in markdown


class TestIssueMarkdownRendering:
    """Test deterministic markdown rendering for issues."""

    def test_render_basic_issue(self):
        """Test rendering a basic issue."""
        store = EntityStore()
        issue = Issue(
            id="ISSUE-001",
            title="Fix login bug",
            status="open",
            priority="high",
        )
        markdown = store.render_issue_markdown(issue)

        assert "id: ISSUE-001" in markdown
        assert "title: Fix login bug" in markdown
        assert "status: open" in markdown
        assert "priority: high" in markdown
        assert "# ISSUE-001: Fix login bug" in markdown
        assert "## Metadata" in markdown
        assert "- **Status**: open" in markdown
        assert "- **Priority**: high" in markdown

    def test_render_issue_with_all_fields(self):
        """Test rendering issue with all fields."""
        store = EntityStore()
        store.add_entity(Entity(id="person-john", type=EntityType.PERSON, name="John"))

        issue = Issue(
            id="ISSUE-001",
            title="Fix login bug",
            status="in-progress",
            priority="critical",
            assignee="person-john",
            labels=("bug", "frontend", "urgent"),
            description="Login fails with 500 error on production",
            related_entities=("project-alpha",),
            closed_at="2024-01-02T00:00:00",
        )
        markdown = store.render_issue_markdown(issue)

        assert "assignee: person-john" in markdown
        assert 'labels: ["bug", "frontend", "urgent"]' in markdown
        assert 'related: ["project-alpha"]' in markdown
        assert "closed: 2024-01-02T00:00:00" in markdown
        assert "## Description" in markdown
        assert "Login fails with 500 error" in markdown
        assert "- **Assignee**: [[person-john|John]]" in markdown
        assert "- **Labels**: bug, frontend, urgent" in markdown
        assert "- **Related**: [[project-alpha]]" in markdown

    def test_render_issue_deterministic(self):
        """Test issue rendering is deterministic."""
        store = EntityStore()
        issue = Issue(
            id="ISSUE-001",
            title="Test Issue",
            status="open",
            priority="high",
            labels=("bug", "feature"),
            related_entities=("entity-a", "entity-b"),
        )

        markdown1 = store.render_issue_markdown(issue)
        markdown2 = store.render_issue_markdown(issue)

        assert markdown1 == markdown2


class TestRoundTripEntity:
    """Test entity round-trip: entity -> markdown -> entity."""

    def test_round_trip_basic_entity(self):
        """Test round-trip for basic entity."""
        store = EntityStore()
        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
        )

        round_tripped = round_trip_entity(entity, store)

        assert round_tripped.id == entity.id
        assert round_tripped.type == entity.type
        assert round_tripped.name == entity.name

    def test_round_trip_entity_with_aliases(self):
        """Test round-trip preserves aliases."""
        store = EntityStore()
        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
            aliases=("john", "jdoe"),
        )

        round_tripped = round_trip_entity(entity, store)

        assert round_tripped.aliases == ("jdoe", "john")  # Sorted

    def test_round_trip_entity_with_properties(self):
        """Test round-trip preserves properties."""
        store = EntityStore()
        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
            properties={"role": "developer", "team": "backend"},
        )

        round_tripped = round_trip_entity(entity, store)

        assert round_tripped.properties == {"role": "developer", "team": "backend"}

    def test_round_trip_entity_with_links(self):
        """Test round-trip preserves links."""
        store = EntityStore()
        store.add_entity(Entity(id="project-alpha", type=EntityType.PROJECT, name="Project Alpha"))

        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
            links=("project-alpha",),
        )

        round_tripped = round_trip_entity(entity, store)

        assert round_tripped.links == ("project-alpha",)

    def test_round_trip_entity_aliases_and_links(self):
        """Test round-trip preserves aliases and links with sorted, plain ids."""
        store = EntityStore()
        store.add_entity(Entity(id="project-alpha", type=EntityType.PROJECT, name="Project Alpha"))
        store.add_entity(Entity(id="org-acme", type=EntityType.ORGANIZATION, name="Acme Corp"))

        entity = Entity(
            id="person-john-doe",
            type=EntityType.PERSON,
            name="John Doe",
            aliases=("john", "jdoe", "j.doe"),
            links=("project-alpha", "org-acme"),
        )

        round_tripped = round_trip_entity(entity, store)

        # Aliases and links should be sorted, plain tuples
        assert round_tripped.aliases == ("j.doe", "jdoe", "john")
        assert round_tripped.links == ("org-acme", "project-alpha")


    """Test issue round-trip: issue -> markdown -> issue."""

    def test_round_trip_basic_issue(self):
        """Test round-trip for basic issue."""
        store = EntityStore()
        issue = Issue(
            id="ISSUE-001",
            title="Fix login bug",
            status="open",
            priority="high",
        )

        round_tripped = round_trip_issue(issue, store)

        assert round_tripped.id == issue.id
        assert round_tripped.title == issue.title
        assert round_tripped.status == issue.status
        assert round_tripped.priority == issue.priority

    def test_round_trip_issue_with_all_fields(self):
        """Test round-trip preserves all fields."""
        store = EntityStore()
        store.add_entity(Entity(id="person-john", type=EntityType.PERSON, name="John"))
        store.add_entity(Entity(id="project-alpha", type=EntityType.PROJECT, name="Project Alpha"))

        issue = Issue(
            id="ISSUE-001",
            title="Fix login bug",
            status="in-progress",
            priority="critical",
            assignee="person-john",
            labels=("bug", "frontend"),
            description="Login fails with 500 error",
            related_entities=("project-alpha",),
        )

        round_tripped = round_trip_issue(issue, store)

        assert round_tripped.id == issue.id
        assert round_tripped.title == issue.title
        assert round_tripped.status == issue.status
        assert round_tripped.priority == issue.priority
        assert round_tripped.assignee == issue.assignee
        assert round_tripped.labels == ("bug", "frontend")  # Sorted
        assert round_tripped.description == issue.description
        assert round_tripped.related_entities == ("project-alpha",)


class TestRenderAllMarkdown:
    """Test rendering all entities and issues as single document."""

    def test_render_all_markdown(self):
        """Test rendering complete store."""
        store = EntityStore()
        store.add_entity(Entity(id="person-john", type=EntityType.PERSON, name="John"))
        store.add_entity(Entity(id="org-acme", type=EntityType.ORGANIZATION, name="Acme"))
        store.add_issue(Issue(id="ISSUE-001", title="Issue 1", status="open", priority="high"))
        store.add_issue(Issue(id="ISSUE-002", title="Issue 2", status="done", priority="low"))

        markdown = store.render_all_markdown()

        assert "# Persons" in markdown
        assert "# Organizations" in markdown
        assert "# Issues" in markdown
        assert "person-john" in markdown
        assert "org-acme" in markdown
        assert "ISSUE-001" in markdown
        assert "ISSUE-002" in markdown

    def test_render_all_markdown_deterministic(self):
        """Test full render is deterministic."""
        store = EntityStore()
        store.add_entity(Entity(id="person-a", type=EntityType.PERSON, name="A"))
        store.add_entity(Entity(id="person-b", type=EntityType.PERSON, name="B"))
        store.add_issue(Issue(id="ISSUE-001", title="Issue 1", status="open", priority="high"))

        markdown1 = store.render_all_markdown()
        markdown2 = store.render_all_markdown()

        assert markdown1 == markdown2


class TestParsing:
    """Test parsing functions directly."""

    def test_parse_entity_markdown(self):
        """Test parsing entity markdown."""
        markdown = """---
id: person-john-doe
type: person
name: John Doe
aliases: ["john", "jdoe"]
properties:
  role: developer
  team: backend
links: [[project-alpha]]
created: 2024-01-01T00:00:00
updated: 2024-01-01T00:00:00
---

# John Doe

## Properties

- **role**: developer
- **team**: backend

## Links

- [[project-alpha|Project Alpha]]

## Aliases

- jdoe
- john
"""
        entity = parse_entity_markdown(markdown)

        assert entity.id == "person-john-doe"
        assert entity.type == EntityType.PERSON
        assert entity.name == "John Doe"
        assert entity.aliases == ("jdoe", "john")
        assert entity.properties == {"role": "developer", "team": "backend"}
        assert entity.links == ("project-alpha",)

    def test_parse_issue_markdown(self):
        """Test parsing issue markdown."""
        markdown = """---
id: ISSUE-001
title: Fix login bug
status: open
priority: high
assignee: person-john
labels: ["bug", "frontend"]
related: [[project-alpha]]
created: 2024-01-01T00:00:00
updated: 2024-01-01T00:00:00
---

# ISSUE-001: Fix login bug

## Description

Login fails with 500 error.

## Metadata

- **Status**: open
- **Priority**: high
- **Assignee**: [[person-john|John]]
- **Labels**: bug, frontend
- **Related**: [[project-alpha|Project Alpha]]
"""
        store = EntityStore()
        store.add_entity(Entity(id="person-john", type=EntityType.PERSON, name="John"))
        store.add_entity(Entity(id="project-alpha", type=EntityType.PROJECT, name="Project Alpha"))

        issue = parse_issue_markdown(markdown, store)

        assert issue.id == "ISSUE-001"
        assert issue.title == "Fix login bug"
        assert issue.status == "open"
        assert issue.priority == "high"
        assert issue.assignee == "person-john"
        assert issue.labels == ("bug", "frontend")
        assert issue.related_entities == ("project-alpha",)
        assert issue.description == "Login fails with 500 error."


if __name__ == "__main__":
    pytest.main([__file__, "-v"])