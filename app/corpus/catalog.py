"""What standards frameworks this app can import.

Static on purpose: browsing the catalog needs no network. Only importing does.
URLs verified against doe.mass.edu — the CVTE ones follow one published pattern.
"""
from __future__ import annotations

from dataclasses import dataclass

CVTE_URL_TEMPLATE = (
    "https://www.doe.mass.edu/ccte/frameworks/program/{slug}/{slug}-standards-skills.docx"
)


@dataclass(frozen=True)
class FrameworkSource:
    slug: str
    name: str
    kind: str        # cvte_docx | academic_pdf
    url: str
    category: str    # "Career & Technical" | "Academic"
    note: str = ""


# (slug, display name) for every MA CVTE program framework.
_CVTE: tuple[tuple[str, str], ...] = (
    ("advanced-manufacturing", "Advanced Manufacturing"),
    ("agricultural-mechanics", "Agricultural Mechanics"),
    ("animal-science", "Animal Science"),
    ("auto-collision", "Auto Collision Repair & Refinishing"),
    ("automotive-technician", "Automotive Technology"),
    ("aviation-maintenance", "Aviation Maintenance"),
    ("biotechnology", "Biotechnology"),
    ("business-technology", "Business Technology"),
    ("cabinetmaking", "Cabinetmaking"),
    ("carpentry", "Carpentry"),
    ("construction-craft-laborer", "Construction Craft Laborer"),
    ("cosmetology", "Cosmetology"),
    ("culinary-arts", "Culinary Arts"),
    ("dental-assisting", "Dental Assisting"),
    ("diesel-tech", "Diesel Technology"),
    ("drafting", "Drafting"),
    ("early-education-care", "Early Education & Care"),
    ("electricity", "Electricity"),
    ("electronics", "Electronics"),
    ("engineering-tech", "Engineering Technology"),
    ("environmental-sci-tech", "Environmental Science & Technology"),
    ("facilities-management", "Facilities Management"),
    ("fashion-tech", "Fashion Technology"),
    ("graphic-design-visual", "Graphic Design & Visual Communication"),
    ("health-assisting", "Health Assisting"),
    ("horticulture", "Horticulture"),
    ("hospitality-management", "Hospitality Management"),
    ("hvac", "HVAC & Refrigeration"),
    ("infosupport-services-networking", "Information Support Services & Networking"),
    ("marine-service-tech", "Marine Service Technology"),
    ("marketing", "Marketing"),
    ("mason-tile-setting", "Masonry & Tile Setting"),
    ("medical-assisting", "Medical Assisting"),
    ("metal-fabrication-joining", "Metal Fabrication & Joining"),
    ("multimedia-prod-broadcast", "Multimedia & Broadcast Production"),
    ("painting-design-tech", "Painting & Design Technology"),
    ("plumbing", "Plumbing"),
    ("power-equipment-tech", "Power Equipment Technology"),
    ("public-safety", "Public Safety"),
    ("robotics-automation-tech", "Robotics & Automation Technology"),
    ("sheet-metalworking", "Sheet Metalworking"),
    ("stationary-engineering", "Stationary Engineering"),
    ("telecom-fiber-optics", "Telecommunications & Fiber Optics"),
    ("veterinary-science", "Veterinary Science"),
    ("web-development", "Web Development"),
)

_ACADEMIC: tuple[FrameworkSource, ...] = (
    FrameworkSource(
        slug="dlcs",
        name="Digital Literacy & Computer Science (K-12)",
        kind="academic_pdf",
        url="https://www.doe.mass.edu/frameworks/dlcs.pdf",
        category="Academic",
        note="Pairs well with any computing CVTE program.",
    ),
)


def list_sources() -> list[FrameworkSource]:
    cvte = [
        FrameworkSource(slug=slug, name=name, kind="cvte_docx",
                        url=CVTE_URL_TEMPLATE.format(slug=slug),
                        category="Career & Technical")
        for slug, name in _CVTE
    ]
    return sorted(cvte + list(_ACADEMIC), key=lambda s: (s.category, s.name))


def find_source(slug: str) -> FrameworkSource | None:
    return next((s for s in list_sources() if s.slug == slug), None)
