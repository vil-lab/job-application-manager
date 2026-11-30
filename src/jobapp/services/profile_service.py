"""Experience profile: CRUD helpers and YAML import/export.

SQLite is the source of truth; YAML is the portable import/export format.
"""

from __future__ import annotations

from typing import Any

import yaml
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from jobapp.db.models import (
    Achievement,
    Education,
    LanguageSkill,
    LetterPreferences,
    Profile,
    Project,
    Reference,
    Skill,
    SkillAlias,
    Tag,
    WorkExperience,
)
from jobapp.domain.schemas import (
    AchievementDoc,
    ContactDoc,
    EducationDoc,
    ExperienceDoc,
    LanguageDoc,
    PreferencesDoc,
    ProfileDoc,
    ProjectDoc,
    ReferenceDoc,
    SkillDoc,
    normalize_tag,
)


class ProfileImportError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("Invalid profile:\n" + "\n".join(errors))
        self.errors = errors


# --------------------------------------------------------------------------- YAML parsing


def _node_line(root: yaml.Node | None, loc: tuple[int | str, ...]) -> int | None:
    """Best-effort: map a pydantic error location to a 1-based YAML line number."""
    node = root
    line = node.start_mark.line + 1 if node is not None else None
    for part in loc:
        if isinstance(node, yaml.MappingNode):
            match = next((v for k, v in node.value if getattr(k, "value", None) == part), None)
            if match is None:
                break
            node = match
        elif isinstance(node, yaml.SequenceNode) and isinstance(part, int):
            if part >= len(node.value):
                break
            node = node.value[part]
        else:
            break
        line = node.start_mark.line + 1
    return line


def parse_profile_yaml(text: str) -> ProfileDoc:
    try:
        data = yaml.safe_load(text)
        root = yaml.compose(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"line {mark.line + 1}: " if mark is not None else ""
        raise ProfileImportError([f"{where}YAML syntax error: {exc}"]) from exc
    if not isinstance(data, dict):
        raise ProfileImportError(["The profile must be a YAML mapping with a 'contact' section."])
    try:
        return ProfileDoc.model_validate(data)
    except ValidationError as exc:
        errors = []
        for err in exc.errors():
            loc = tuple(err["loc"])
            line = _node_line(root, loc)
            path = ".".join(str(p) for p in loc) or "(root)"
            prefix = f"line {line}: " if line else ""
            errors.append(f"{prefix}{path}: {err['msg']}")
        raise ProfileImportError(errors) from exc


def dump_profile_yaml(doc: ProfileDoc) -> str:
    data = doc.model_dump(mode="json", exclude_none=True, exclude_defaults=False)
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)


# --------------------------------------------------------------------------- loading


def _profile_query() -> Any:
    return select(Profile).options(
        selectinload(Profile.preferences),
        selectinload(Profile.experiences)
        .selectinload(WorkExperience.achievements)
        .selectinload(Achievement.tags),
        selectinload(Profile.projects)
        .selectinload(Project.achievements)
        .selectinload(Achievement.tags),
        selectinload(Profile.achievements).selectinload(Achievement.tags),
        selectinload(Profile.skills).selectinload(Skill.aliases),
        selectinload(Profile.education),
        selectinload(Profile.languages),
        selectinload(Profile.references),
    )


def get_profile(session: Session) -> Profile | None:
    result: Profile | None = session.scalars(_profile_query().order_by(Profile.id)).first()
    return result


def get_or_create_profile(session: Session, full_name: str = "Your Name") -> Profile:
    profile = get_profile(session)
    if profile is None:
        profile = Profile(full_name=full_name, preferences=LetterPreferences())
        session.add(profile)
        session.flush()
    elif profile.preferences is None:
        profile.preferences = LetterPreferences()
        session.flush()
    return profile


# --------------------------------------------------------------------------- tags


def get_or_create_tags(session: Session, names: list[str]) -> list[Tag]:
    normalized: list[str] = []
    for name in names:
        norm = normalize_tag(name)
        if norm and norm not in normalized:
            normalized.append(norm)
    if not normalized:
        return []
    existing = {t.name: t for t in session.scalars(select(Tag).where(Tag.name.in_(normalized)))}
    existing.update({o.name: o for o in session.new if isinstance(o, Tag)})
    tags: list[Tag] = []
    for name in normalized:
        tag = existing.get(name)
        if tag is None:
            tag = Tag(name=name)
            session.add(tag)
            existing[name] = tag
        tags.append(tag)
    return tags


def all_tag_names(session: Session) -> list[str]:
    return list(session.scalars(select(Tag.name).order_by(Tag.name)))


# --------------------------------------------------------------------------- import / export


def _apply_achievement(session: Session, ach: Achievement, doc: AchievementDoc) -> None:
    ach.text = doc.text
    ach.metric_value = doc.metric
    ach.metric_context = doc.metric_context
    ach.is_active = doc.active
    ach.tags = get_or_create_tags(session, doc.tags)


def _new_achievement(
    session: Session, profile: Profile, doc: AchievementDoc, order: int
) -> Achievement:
    ach = Achievement(profile=profile, sort_order=order, text=doc.text)
    session.add(ach)
    _apply_achievement(session, ach, doc)
    return ach


def import_profile(session: Session, doc: ProfileDoc) -> Profile:
    """Replace the stored profile with ``doc`` (single-profile app)."""
    for old in session.scalars(select(Profile)).all():
        session.delete(old)
    session.flush()
    c = doc.contact
    with session.no_autoflush:
        profile = Profile(
            full_name=c.full_name,
            headline=c.headline,
            email=c.email,
            phone=c.phone,
            location=c.location,
            website=c.website,
            linkedin=c.linkedin,
            github=c.github,
            summary=doc.summary,
        )
        session.add(profile)
        _apply_preferences(profile, doc.preferences)
        order = 0
        for i, e in enumerate(doc.experience):
            exp = WorkExperience(profile=profile, sort_order=i)
            _apply_experience(exp, e)
            session.add(exp)
            for a in e.achievements:
                ach = _new_achievement(session, profile, a, order)
                ach.experience = exp
                order += 1
        for i, p in enumerate(doc.projects):
            proj = Project(profile=profile, sort_order=i)
            _apply_project(proj, p)
            session.add(proj)
            for a in p.achievements:
                ach = _new_achievement(session, profile, a, order)
                ach.project = proj
                order += 1
        for a in doc.achievements:
            _new_achievement(session, profile, a, order)
            order += 1
        for s in doc.skills:
            skill = Skill(profile=profile)
            _apply_skill(skill, s)
            session.add(skill)
        for i, ed in enumerate(doc.education):
            edu = Education(profile=profile, sort_order=i)
            _apply_education(edu, ed)
            session.add(edu)
        for lang in doc.languages:
            session.add(
                LanguageSkill(profile=profile, language=lang.language, proficiency=lang.proficiency)
            )
        for i, ref in enumerate(doc.references):
            reference = Reference(profile=profile, sort_order=i)
            _apply_reference(reference, ref)
            session.add(reference)
    session.flush()
    session.expire_all()
    refreshed = get_profile(session)
    assert refreshed is not None
    return refreshed


def import_profile_yaml(session: Session, text: str) -> Profile:
    return import_profile(session, parse_profile_yaml(text))


def _achievement_doc(a: Achievement) -> AchievementDoc:
    return AchievementDoc(
        text=a.text,
        metric=a.metric_value,
        metric_context=a.metric_context,
        tags=a.tag_names,
        active=a.is_active,
    )


def profile_to_doc(profile: Profile) -> ProfileDoc:
    prefs = profile.preferences
    return ProfileDoc(
        contact=ContactDoc(
            full_name=profile.full_name,
            headline=profile.headline,
            email=profile.email,
            phone=profile.phone,
            location=profile.location,
            website=profile.website,
            linkedin=profile.linkedin,
            github=profile.github,
        ),
        summary=profile.summary,
        preferences=PreferencesDoc(
            tone=prefs.default_tone,
            length=prefs.default_length,
            language=prefs.default_language,
            gap_handling=prefs.gap_handling,
            signature=prefs.signature,
        )
        if prefs
        else PreferencesDoc(),
        experience=[
            ExperienceDoc(
                company=e.company,
                role=e.role,
                location=e.location,
                start=e.start_month,
                end=e.end_month,
                employment_type=e.employment_type,
                description=e.description,
                achievements=[_achievement_doc(a) for a in e.achievements],
            )
            for e in profile.experiences
        ],
        projects=[
            ProjectDoc(
                name=p.name,
                description=p.description,
                url=p.url,
                start=p.start_month,
                end=p.end_month,
                achievements=[_achievement_doc(a) for a in p.achievements],
            )
            for p in profile.projects
        ],
        achievements=[
            _achievement_doc(a)
            for a in profile.achievements
            if a.experience_id is None and a.project_id is None
        ],
        skills=[
            SkillDoc(
                name=s.name,
                category=s.category,
                level=s.level,
                years=s.years,
                aliases=s.alias_names,
            )
            for s in profile.skills
        ],
        education=[
            EducationDoc(
                institution=ed.institution,
                degree=ed.degree,
                field=ed.field,
                start=ed.start_month,
                end=ed.end_month,
                notes=ed.notes,
            )
            for ed in profile.education
        ],
        languages=[
            LanguageDoc(language=lang.language, proficiency=lang.proficiency)
            for lang in profile.languages
        ],
        references=[reference_doc(r) for r in profile.references],
    )


def export_profile_yaml(session: Session) -> str:
    profile = get_profile(session)
    if profile is None:
        raise LookupError("No profile stored yet.")
    return dump_profile_yaml(profile_to_doc(profile))


# --------------------------------------------------------------------------- field mappers


def _apply_preferences(profile: Profile, doc: PreferencesDoc) -> None:
    prefs = profile.preferences or LetterPreferences()
    prefs.default_tone = doc.tone.value
    prefs.default_length = doc.length.value
    prefs.default_language = doc.language
    prefs.gap_handling = doc.gap_handling.value
    prefs.signature = doc.signature
    profile.preferences = prefs


def _apply_experience(exp: WorkExperience, doc: ExperienceDoc) -> None:
    assert doc.start is not None
    exp.company = doc.company
    exp.role = doc.role
    exp.location = doc.location
    exp.start_month = doc.start
    exp.end_month = doc.end
    exp.employment_type = doc.employment_type
    exp.description = doc.description


def _apply_project(proj: Project, doc: ProjectDoc) -> None:
    proj.name = doc.name
    proj.description = doc.description
    proj.url = doc.url
    proj.start_month = doc.start
    proj.end_month = doc.end


def _apply_skill(skill: Skill, doc: SkillDoc) -> None:
    skill.name = doc.name
    skill.category = doc.category
    skill.level = doc.level
    skill.years = doc.years
    wanted: list[str] = []
    for alias in doc.aliases:
        alias = alias.strip()
        if alias and alias.lower() not in {w.lower() for w in wanted}:
            wanted.append(alias)
    skill.aliases = [SkillAlias(alias=a) for a in wanted]


def _apply_education(edu: Education, doc: EducationDoc) -> None:
    edu.institution = doc.institution
    edu.degree = doc.degree
    edu.field = doc.field
    edu.start_month = doc.start
    edu.end_month = doc.end
    edu.notes = doc.notes


def _apply_reference(ref: Reference, doc: ReferenceDoc) -> None:
    for field in ReferenceDoc.model_fields:
        setattr(ref, field, getattr(doc, field))


def reference_doc(ref: Reference) -> ReferenceDoc:
    return ReferenceDoc.model_validate(
        {field: getattr(ref, field) for field in ReferenceDoc.model_fields}
    )


# --------------------------------------------------------------------------- UI CRUD helpers


def save_contact(session: Session, contact: ContactDoc, summary: str | None) -> Profile:
    profile = get_or_create_profile(session, contact.full_name)
    for field in ContactDoc.model_fields:
        setattr(profile, field, getattr(contact, field))
    profile.summary = summary
    session.flush()
    return profile


def save_preferences(session: Session, doc: PreferencesDoc) -> None:
    _apply_preferences(get_or_create_profile(session), doc)
    session.flush()


def save_experience(session: Session, doc: ExperienceDoc, experience_id: int | None = None) -> int:
    profile = get_or_create_profile(session)
    if experience_id is None:
        exp = WorkExperience(profile=profile, sort_order=len(profile.experiences))
        session.add(exp)
    else:
        exp = session.get_one(WorkExperience, experience_id)
    _apply_experience(exp, doc)
    session.flush()
    return exp.id


def save_project(session: Session, doc: ProjectDoc, project_id: int | None = None) -> int:
    profile = get_or_create_profile(session)
    if project_id is None:
        proj = Project(profile=profile, sort_order=len(profile.projects))
        session.add(proj)
    else:
        proj = session.get_one(Project, project_id)
    _apply_project(proj, doc)
    session.flush()
    return proj.id


def save_achievement(
    session: Session,
    doc: AchievementDoc,
    achievement_id: int | None = None,
    *,
    experience_id: int | None = None,
    project_id: int | None = None,
) -> int:
    if experience_id is not None and project_id is not None:
        raise ValueError("An achievement belongs to a job or a project, not both.")
    profile = get_or_create_profile(session)
    if achievement_id is None:
        ach = Achievement(profile=profile, sort_order=len(profile.achievements), text=doc.text)
        session.add(ach)
    else:
        ach = session.get_one(Achievement, achievement_id)
    ach.experience_id = experience_id
    ach.project_id = project_id
    _apply_achievement(session, ach, doc)
    session.flush()
    return ach.id


def save_skill(session: Session, doc: SkillDoc, skill_id: int | None = None) -> int:
    profile = get_or_create_profile(session)
    if skill_id is None:
        skill = Skill(profile=profile, name=doc.name)
        session.add(skill)
    else:
        skill = session.get_one(Skill, skill_id)
    _apply_skill(skill, doc)
    session.flush()
    return skill.id


def save_education(session: Session, doc: EducationDoc, education_id: int | None = None) -> int:
    profile = get_or_create_profile(session)
    if education_id is None:
        edu = Education(profile=profile, sort_order=len(profile.education))
        session.add(edu)
    else:
        edu = session.get_one(Education, education_id)
    _apply_education(edu, doc)
    session.flush()
    return edu.id


def save_language(session: Session, doc: LanguageDoc, language_id: int | None = None) -> int:
    profile = get_or_create_profile(session)
    if language_id is None:
        lang = LanguageSkill(profile=profile, language=doc.language)
        session.add(lang)
    else:
        lang = session.get_one(LanguageSkill, language_id)
    lang.language = doc.language
    lang.proficiency = doc.proficiency
    session.flush()
    return lang.id


def save_reference(session: Session, doc: ReferenceDoc, reference_id: int | None = None) -> int:
    profile = get_or_create_profile(session)
    if reference_id is None:
        ref = Reference(profile=profile, sort_order=len(profile.references))
        session.add(ref)
    else:
        ref = session.get_one(Reference, reference_id)
    _apply_reference(ref, doc)
    session.flush()
    return ref.id


_DELETABLE: dict[str, type[Any]] = {
    "experience": WorkExperience,
    "project": Project,
    "achievement": Achievement,
    "skill": Skill,
    "education": Education,
    "language": LanguageSkill,
    "reference": Reference,
}


def delete_item(session: Session, kind: str, item_id: int) -> None:
    model = _DELETABLE[kind]
    obj = session.get(model, item_id)
    if obj is not None:
        session.delete(obj)
        session.flush()


def readiness_problems(profile: Profile | None) -> list[str]:
    """What must be added before a letter can be generated."""
    if profile is None:
        return ["Create your profile (Profile page) or import a YAML file."]
    problems = []
    if not profile.full_name or profile.full_name == "Your Name":
        problems.append("Add your name.")
    if not profile.experiences and not profile.projects:
        problems.append("Add at least one job or project.")
    active = [a for a in profile.achievements if a.is_active]
    if len(active) < 3:
        problems.append(f"Add at least 3 achievements (you have {len(active)}).")
    return problems
