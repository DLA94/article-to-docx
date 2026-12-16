"""Dataclasses and serialization helpers for article-to-docx."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Article:
    site: str
    url: str
    title: str
    platform: str
    account: str
    author: str
    publish_date: str
    body_html: str
    fetch_method: str = "http"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Article:
        return cls(**data)


@dataclass
class RemovedItem:
    position: str
    kind: str
    snippet: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RemovedItem:
        return cls(**data)


@dataclass
class MediaPlaceholder:
    kind: str
    title: str
    url: str
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MediaPlaceholder:
        return cls(**data)


@dataclass
class InferredHeading:
    level: str
    text: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InferredHeading:
        return cls(**data)


@dataclass
class ImageRecord:
    src: str
    local_path: str
    orig_format: str
    final_format: str
    status: str
    error: str = ""
    orig_size: str = ""
    hd_path: str = ""
    hd_size: str = ""
    hd_engine: str = ""
    hd_status: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ImageRecord:
        return cls(**data)


@dataclass
class EditRecord:
    block_id: str
    op: str
    edit_type: str
    old_text: str
    new_text: str
    reason: str
    applied: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EditRecord:
        return cls(**data)


@dataclass
class VerifyResult:
    status: str
    raw_to_clean_ratio: float
    raw_docx_ratio: float
    polished_docx_ratio: float | None = None
    polish_drift_ratio: float | None = None
    raw_img_count: int = 0
    docx_img_count: int = 0
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    layout_issues: list[str] = field(default_factory=list)
    verify_rounds: int = 1
    max_verify_rounds: int = 5
    verify_round_logs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VerifyResult:
        return cls(**data)


@dataclass
class ArticleState:
    article: Article
    collected_date: str
    template_id: str
    raw_body_text: str
    raw_img_count: int
    removed_svg_count: int = 0
    formula_count: int = 0
    removed_promos: list[RemovedItem] = field(default_factory=list)
    media_placeholders: list[MediaPlaceholder] = field(default_factory=list)
    inferred_headings: list[InferredHeading] = field(default_factory=list)
    images: list[ImageRecord] = field(default_factory=list)
    edits: list[EditRecord] = field(default_factory=list)
    unapplied_edits: list[EditRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    verify_result: VerifyResult | None = None
    raw_docx_path: str = ""
    raw_md_path: str = ""
    polished_docx_path: str = ""
    polished_md_path: str = ""
    indent_mode: str = "none"
    hd_images_mode: str = "off"
    hd_max_width: int = 1280

    def to_dict(self) -> dict[str, Any]:
        return {
            "article": self.article.to_dict(),
            "collected_date": self.collected_date,
            "template_id": self.template_id,
            "raw_body_text": self.raw_body_text,
            "raw_img_count": self.raw_img_count,
            "removed_svg_count": self.removed_svg_count,
            "formula_count": self.formula_count,
            "removed_promos": [x.to_dict() for x in self.removed_promos],
            "media_placeholders": [x.to_dict() for x in self.media_placeholders],
            "inferred_headings": [x.to_dict() for x in self.inferred_headings],
            "images": [x.to_dict() for x in self.images],
            "edits": [x.to_dict() for x in self.edits],
            "unapplied_edits": [x.to_dict() for x in self.unapplied_edits],
            "warnings": list(self.warnings),
            "verify_result": self.verify_result.to_dict() if self.verify_result else None,
            "raw_docx_path": self.raw_docx_path,
            "raw_md_path": self.raw_md_path,
            "polished_docx_path": self.polished_docx_path,
            "polished_md_path": self.polished_md_path,
            "indent_mode": self.indent_mode,
            "hd_images_mode": self.hd_images_mode,
            "hd_max_width": self.hd_max_width,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArticleState:
        return cls(
            article=Article.from_dict(data["article"]),
            collected_date=data["collected_date"],
            template_id=data["template_id"],
            raw_body_text=data["raw_body_text"],
            raw_img_count=data["raw_img_count"],
            removed_svg_count=data.get("removed_svg_count", 0),
            formula_count=data.get("formula_count", 0),
            removed_promos=[RemovedItem.from_dict(x) for x in data.get("removed_promos", [])],
            media_placeholders=[MediaPlaceholder.from_dict(x) for x in data.get("media_placeholders", [])],
            inferred_headings=[InferredHeading.from_dict(x) for x in data.get("inferred_headings", [])],
            images=[ImageRecord.from_dict(x) for x in data.get("images", [])],
            edits=[EditRecord.from_dict(x) for x in data.get("edits", [])],
            unapplied_edits=[EditRecord.from_dict(x) for x in data.get("unapplied_edits", [])],
            warnings=list(data.get("warnings", [])),
            verify_result=VerifyResult.from_dict(data["verify_result"]) if data.get("verify_result") else None,
            raw_docx_path=data.get("raw_docx_path", ""),
            raw_md_path=data.get("raw_md_path", ""),
            polished_docx_path=data.get("polished_docx_path", ""),
            polished_md_path=data.get("polished_md_path", ""),
            indent_mode=data.get("indent_mode", "none"),
            hd_images_mode=data.get("hd_images_mode", "off"),
            hd_max_width=data.get("hd_max_width", 1280),
        )
