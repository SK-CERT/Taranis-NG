"""initialize default data.

Revision ID: e46b55f712f9
Revises: 094b85ef4dcf
Create Date: 2022-06-03 11:08:51.663784

"""

from __future__ import annotations

import logging
from enum import Enum, auto

import sqlalchemy as sa
from alembic import op
from sqlalchemy import orm
from sqlalchemy.orm import declarative_base

Base = declarative_base()


# revision identifiers, used by Alembic.
revision = "e46b55f712f9"
down_revision = "094b85ef4dcf"
branch_labels = None
depends_on = None

logger = logging.getLogger(f"alembic.{revision}")


class PermissionREVe46b55f712f9(Base):
    """The permission table as this revision sees it."""

    __tablename__ = "permission"

    id = sa.Column(sa.String, primary_key=True)
    name = sa.Column(sa.String(), unique=True, nullable=False)
    description = sa.Column(sa.String())


class RoleREVe46b55f712f9(Base):
    """The role table as this revision sees it."""

    __tablename__ = "role"

    id = sa.Column(sa.Integer, primary_key=True)
    name = sa.Column(sa.String(64), unique=True, nullable=False)
    description = sa.Column(sa.String())
    permissions = orm.relationship(PermissionREVe46b55f712f9, secondary="role_permission")

    def __init__(self, name: str, description: str, permissions: list[PermissionREVe46b55f712f9]) -> None:
        """Create a role row."""
        self.id = None
        self.name = name
        self.description = description
        self.permissions = permissions


class RolePermissionREVe46b55f712f9(Base):
    """The role_permission table as this revision sees it."""

    __tablename__ = "role_permission"
    role_id = sa.Column(sa.Integer, sa.ForeignKey("role.id"), primary_key=True)
    permission_id = sa.Column(sa.String, sa.ForeignKey("permission.id"), primary_key=True)


class AttributeTypeREVe46b55f712f9(Enum):
    """Attribute type enum as it existed for this revision."""

    STRING = auto()
    NUMBER = auto()
    BOOLEAN = auto()
    RADIO = auto()
    ENUM = auto()
    TEXT = auto()
    RICH_TEXT = auto()
    DATE = auto()
    TIME = auto()
    DATE_TIME = auto()
    LINK = auto()
    ATTACHMENT = auto()
    TLP = auto()
    CPE = auto()
    CVE = auto()
    CVSS = auto()


class AttributeValidatorREVe46b55f712f9(Enum):
    """Attribute-validator enum as it existed for this revision."""

    NONE = auto()
    EMAIL = auto()
    NUMBER = auto()
    RANGE = auto()
    REGEXP = auto()


class AttributeREVe46b55f712f9(Base):
    """The attribute table as this revision sees it."""

    __tablename__ = "attribute"

    id = sa.Column(sa.Integer, primary_key=True)
    name = sa.Column(sa.String(), nullable=False)
    description = sa.Column(sa.String())
    type = sa.Column(sa.Enum(AttributeTypeREVe46b55f712f9))
    default_value = sa.Column(sa.String())
    validator = sa.Column(sa.Enum(AttributeValidatorREVe46b55f712f9))
    validator_parameter = sa.Column(sa.String())

    def __init__(
        self,
        name: str,
        description: str,
        attribute_type: AttributeTypeREVe46b55f712f9,
        default_value: str | None,
        validator: AttributeValidatorREVe46b55f712f9 | None,
        validator_parameter: str | None,
    ) -> None:
        """Create an attribute row."""
        self.id = None
        self.name = name
        self.description = description
        self.type = attribute_type
        self.default_value = default_value
        self.validator = validator
        self.validator_parameter = validator_parameter


class AttributeEnumREVe46b55f712f9(Base):
    """The attribute_enum table as this revision sees it."""

    __tablename__ = "attribute_enum"

    id = sa.Column(sa.Integer, primary_key=True)
    index = sa.Column(sa.Integer)
    value = sa.Column(sa.String(), nullable=False)
    description = sa.Column(sa.String())
    imported = sa.Column(sa.Boolean, default=False)
    attribute_id = sa.Column(sa.Integer, sa.ForeignKey("attribute.id"))

    def __init__(self, index: int, value: str, description: str, attribute_id: int) -> None:
        """Create an attribute enum row."""
        self.id = None
        self.index = index
        self.value = value
        self.description = description
        self.attribute_id = attribute_id


class AttributeGroupItemREVe46b55f712f9(Base):
    """The attribute_group_item table as this revision sees it."""

    __tablename__ = "attribute_group_item"

    id = sa.Column(sa.Integer, primary_key=True)
    title = sa.Column(sa.String())
    description = sa.Column(sa.String())
    index = sa.Column(sa.Integer)
    min_occurrence = sa.Column(sa.Integer)
    max_occurrence = sa.Column(sa.Integer)
    attribute_group_id = sa.Column(sa.Integer, sa.ForeignKey("attribute_group.id"))
    attribute_id = sa.Column(sa.Integer, sa.ForeignKey("attribute.id"))

    def __init__(
        self,
        title: str,
        description: str,
        index: int,
        min_occurrence: int,
        max_occurrence: int,
        attribute_group_id: int,
        attribute_id: int,
    ) -> None:
        """Create an attribute group item row."""
        self.id = None
        self.title = title
        self.description = description
        self.index = index
        self.min_occurrence = min_occurrence
        self.max_occurrence = max_occurrence
        self.attribute_group_id = attribute_group_id
        self.attribute_id = attribute_id


class AttributeGroupREVe46b55f712f9(Base):
    """The attribute_group table as this revision sees it."""

    __tablename__ = "attribute_group"

    id = sa.Column(sa.Integer, primary_key=True)
    title = sa.Column(sa.String())
    description = sa.Column(sa.String())
    section = sa.Column(sa.Integer)
    section_title = sa.Column(sa.String())
    index = sa.Column(sa.Integer)
    report_item_type_id = sa.Column(sa.Integer, sa.ForeignKey("report_item_type.id"))

    def __init__(
        self,
        title: str,
        description: str,
        section: int | None,
        section_title: str | None,
        index: int,
        report_item_type_id: int,
    ) -> None:
        """Create an attribute group row."""
        self.id = None
        self.title = title
        self.description = description
        self.section = section
        self.section_title = section_title
        self.index = index
        self.report_item_type_id = report_item_type_id


class ReportItemTypeREVe46b55f712f9(Base):
    """The report_item_type table as this revision sees it."""

    __tablename__ = "report_item_type"

    id = sa.Column(sa.Integer, primary_key=True)
    title = sa.Column(sa.String())
    description = sa.Column(sa.String())

    def __init__(self, title: str, description: str) -> None:
        """Create a report item type row."""
        self.id = None
        self.title = title
        self.description = description


# Values of the MISP Attribute Type attribute, in index order.
MISP_ATTRIBUTE_TYPES = (
    "md5",
    "sha1",
    "sha256",
    "filename",
    "pbd",
    "filename|md5",
    "filename|sha1",
    "filename|sha256",
    "ip-src",
    "ip-dst",
    "hostname",
    "domain",
    "domain|ip",
    "email-src",
    "eppn",
    "email-dst",
    "email-subject",
    "email-attachment",
    "email-body",
    "float",
    "url",
    "http-method",
    "user-agent",
    "ja3-fingerprint-md5",
    "hassh-md5",
    "hasshserver-md5",
    "reg-key",
    "regkey|value",
    "AS",
    "snort",
    "bro",
    "zeek",
    "community-id",
    "pattern-in-traffic",
    "pattern-in-memory",
    "yara",
    "stix2-pattern",
    "sigma",
    "gene",
    "kusto-query",
    "mime-type",
    "identity-card-number",
    "cookie",
    "vulnerability",
    "weakness",
    "link",
    "comment",
    "text",
    "hex",
    "other",
    "named pipe",
    "mutex",
    "target-user",
    "target-email",
    "target-machine",
    "target-org",
    "target-location",
    "target-external",
    "btc",
    "dash",
    "xmr",
    "iban",
    "bic",
    "bank-account-nr",
    "aba-rtn",
    "bin",
    "cc-number",
    "prtn",
    "phone-number",
    "threat-actor",
    "campaign-name",
    "campaign-id",
    "malware-type",
    "uri",
    "authentihash",
    "ssdeep",
    "implash",
    "pahash",
    "impfuzzy",
    "sha224",
    "sha384",
    "sha512",
    "sha512/224",
    "sha512/256",
    "tlsh",
    "cdhash",
    "filename|authentihash",
    "filename|ssdeep",
    "filename|implash",
    "filename|impfuzzy",
    "filename|pehash",
    "filename|sha224",
    "filename|sha384",
    "filename|sha512",
    "filename|sha512/224",
    "filename|sha512/256",
    "filename|tlsh",
    "windows-scheduled-task",
    "windows-service-name",
    "windows-service-displayname",
    "whois-registrant-email",
    "whois-registrant-phone",
    "whois-registrant-name",
    "whois-registrant-org",
    "whois-registrar",
    "whois-creation-date",
    "x509-fingerprint-sha1",
    "x509-fingerprint-md5",
    "x509-fingerprint-sha256",
    "dns-soa-email",
    "size-in-bytes",
    "counter",
    "datetime",
    "cpe",
    "port",
    "ip-dist|port",
    "ip-src|port",
    "hostname|port",
    "mac-address",
    "mac-eui-64",
    "email-dst-display-name",
    "email-src-display-name",
    "email-header",
    "email-reply-to",
    "email-x-mailer",
    "email-mime-boundary",
    "email-thread-index",
    "email-message-id",
    "github-username",
    "github-repository",
    "githzb-organisation",
    "jabber-id",
    "twitter-id",
    "first-name",
    "middle-name",
    "last-name",
    "date-of-birth",
    "gender",
    "passport-number",
    "passport-country",
    "passport-expiration",
    "redress-number",
    "nationality",
    "visa-number",
    "issue-date-of-the-visa",
    "primary-residence",
    "country-of-residence",
    "special-service-request",
    "frequent-flyer-number",
    "travel-details",
    "payments-details",
    "place-port-of-original-embarkation",
    "passenger-name-record-locator-number",
    "mobile-application-id",
    "chrome-extension-id",
    "cortex",
    "boolean",
    "anonymised",
)


def _add_admin_role(session: orm.Session) -> None:
    """If no roles exist, add the default Admin role with every permission."""
    if not session.query(RoleREVe46b55f712f9).all():
        logger.info("Adding default Admin role.")
        admin_role = RoleREVe46b55f712f9("Admin", "Administrator role", session.query(PermissionREVe46b55f712f9).all())
        session.add(admin_role)
        session.commit()


def _add_basic_attributes(session: orm.Session) -> None:
    """Add the default attributes, from Text to Impact, that are missing."""
    if not session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first():
        logger.info("Adding default Text attribute.")
        attr_string = AttributeREVe46b55f712f9("Text", "Simple text box", AttributeTypeREVe46b55f712f9.STRING, None, None, None)
        session.add(attr_string)
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="Text Area").first():
        logger.info("Adding default Text Area attribute.")
        attr_text = AttributeREVe46b55f712f9("Text Area", "Simple text area", AttributeTypeREVe46b55f712f9.TEXT, None, None, None)
        session.add(attr_text)
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="TLP").first():
        logger.info("Adding default TLP attribute.")
        attr_tlp = AttributeREVe46b55f712f9("TLP", "Traffic Light Protocol element", AttributeTypeREVe46b55f712f9.TLP, None, None, None)
        session.add(attr_tlp)
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="CPE").first():
        logger.info("Adding default CPE attribute.")
        attr_cpe = AttributeREVe46b55f712f9("CPE", "Common Platform Enumeration element", AttributeTypeREVe46b55f712f9.CPE, None, None, None)
        session.add(attr_cpe)
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="CVSS").first():
        logger.info("Adding default CVSS attribute.")
        attr_cvss = AttributeREVe46b55f712f9(
            "CVSS",
            "Common Vulnerability Scoring System element",
            AttributeTypeREVe46b55f712f9.CVSS,
            None,
            None,
            None,
        )
        session.add(attr_cvss)
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="CVE").first():
        logger.info("Adding default CVE attribute.")
        attr_cve = AttributeREVe46b55f712f9(
            "CVE",
            "Common Vulnerabilities and Exposures element",
            AttributeTypeREVe46b55f712f9.CVE,
            None,
            None,
            None,
        )
        session.add(attr_cve)
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="Date").first():
        logger.info("Adding default Date attribute.")
        attr_date = AttributeREVe46b55f712f9("Date", "Date picker", AttributeTypeREVe46b55f712f9.DATE, None, None, None)
        session.add(attr_date)
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="Confidentiality").first():
        logger.info("Adding default Confidentiality attribute.")
        attr_conf = AttributeREVe46b55f712f9(
            "Confidentiality",
            "Radio box for confidentiality level",
            AttributeTypeREVe46b55f712f9.RADIO,
            None,
            None,
            None,
        )
        session.add(attr_conf)
        session.commit()
        session.add(AttributeEnumREVe46b55f712f9(0, "UNRESTRICTED", "", attr_conf.id))
        session.add(AttributeEnumREVe46b55f712f9(1, "CLASSIFIED", "", attr_conf.id))
        session.add(AttributeEnumREVe46b55f712f9(2, "CONFIDENTIAL", "", attr_conf.id))
        session.add(AttributeEnumREVe46b55f712f9(3, "SECRET", "", attr_conf.id))
        session.add(AttributeEnumREVe46b55f712f9(4, "TOP SECRET", "", attr_conf.id))
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="Impact").first():
        logger.info("Adding default Impact attribute.")
        attr_impact = AttributeREVe46b55f712f9("Impact", "Combo box for impact level", AttributeTypeREVe46b55f712f9.ENUM, None, None, None)
        session.add(attr_impact)
        session.commit()
        session.add(
            AttributeEnumREVe46b55f712f9(
                0,
                "Malicious code execution affecting overall confidentiality, integrity, and availability of the system",
                "",
                attr_impact.id,
            ),
        )
        session.add(AttributeEnumREVe46b55f712f9(1, "Malicious code execution", "", attr_impact.id))
        session.add(AttributeEnumREVe46b55f712f9(2, "Denial of service", "", attr_impact.id))
        session.add(AttributeEnumREVe46b55f712f9(3, "Privilege escalation", "", attr_impact.id))
        session.add(AttributeEnumREVe46b55f712f9(4, "Information exposure", "", attr_impact.id))
        session.add(AttributeEnumREVe46b55f712f9(5, "Unauthorized access to the system", "", attr_impact.id))
        session.add(AttributeEnumREVe46b55f712f9(6, "Unauthorized change in system", "", attr_impact.id))
        session.commit()


def _add_misp_attributes(session: orm.Session) -> None:
    """Add the default MISP attributes that are missing."""
    if not session.query(AttributeREVe46b55f712f9).filter_by(name="Additional Data").first():
        logger.info("Adding default Additional Data attribute.")
        attr_attribute_data = AttributeREVe46b55f712f9(
            "Additional Data",
            "Radio box for MISP additional data",
            AttributeTypeREVe46b55f712f9.RADIO,
            None,
            None,
            None,
        )
        session.add(attr_attribute_data)
        session.commit()
        session.add(AttributeEnumREVe46b55f712f9(0, "For Intrusion Detection System", "", attr_attribute_data.id))
        session.add(AttributeEnumREVe46b55f712f9(1, "Disable Correlation", "", attr_attribute_data.id))
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="MISP Event Distribution").first():
        logger.info("Adding default MISP Event Distribution attribute.")
        attr_event_distribution = AttributeREVe46b55f712f9(
            "MISP Event Distribution",
            "Combo box for MISP event distribution",
            AttributeTypeREVe46b55f712f9.ENUM,
            None,
            None,
            None,
        )
        session.add(attr_event_distribution)
        session.commit()
        session.add(AttributeEnumREVe46b55f712f9(0, "Your organisation only", "", attr_event_distribution.id))
        session.add(AttributeEnumREVe46b55f712f9(1, "This community only", "", attr_event_distribution.id))
        session.add(AttributeEnumREVe46b55f712f9(2, "Connected communities", "", attr_event_distribution.id))
        session.add(AttributeEnumREVe46b55f712f9(3, "All communities", "", attr_event_distribution.id))
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="MISP Event Threat Level").first():
        logger.info("Adding default MISP Event Threat Level attribute.")
        attr_event_threat_level = AttributeREVe46b55f712f9(
            "MISP Event Threat Level",
            "Combo box for MISP event threat level",
            AttributeTypeREVe46b55f712f9.ENUM,
            None,
            None,
            None,
        )
        session.add(attr_event_threat_level)
        session.commit()
        session.add(AttributeEnumREVe46b55f712f9(0, "High", "", attr_event_threat_level.id))
        session.add(AttributeEnumREVe46b55f712f9(1, "Medium", "", attr_event_threat_level.id))
        session.add(AttributeEnumREVe46b55f712f9(2, "Low", "", attr_event_threat_level.id))
        session.add(AttributeEnumREVe46b55f712f9(3, "Undefined", "", attr_event_threat_level.id))
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="MISP Event Analysis").first():
        logger.info("Adding default MISP Event Analysis attribute.")
        attr_event_analysis = AttributeREVe46b55f712f9(
            "MISP Event Analysis",
            "Combo box for MISP event analysis",
            AttributeTypeREVe46b55f712f9.ENUM,
            None,
            None,
            None,
        )
        session.add(attr_event_analysis)
        session.commit()
        session.add(AttributeEnumREVe46b55f712f9(0, "Initial", "", attr_event_analysis.id))
        session.add(AttributeEnumREVe46b55f712f9(1, "Ongoing", "", attr_event_analysis.id))
        session.add(AttributeEnumREVe46b55f712f9(2, "Completed", "", attr_event_analysis.id))
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="MISP Attribute Category").first():
        logger.info("Adding default MISP Attribute Category attribute.")
        attr_attribute_category = AttributeREVe46b55f712f9(
            "MISP Attribute Category",
            "Combo box for MISP attribute category",
            AttributeTypeREVe46b55f712f9.ENUM,
            None,
            None,
            None,
        )
        session.add(attr_attribute_category)
        session.commit()
        session.add(AttributeEnumREVe46b55f712f9(0, "Internal reference", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(1, "Targeting data", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(2, "Antivirus detection", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(3, "Payload delivery", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(4, "Artifacts dropped", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(5, "Payload installation", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(6, "Persistence mechanism", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(7, "Network activity", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(8, "Payload type", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(9, "Attribution", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(10, "External analysis", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(11, "Financial fraud", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(12, "Support Tool", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(13, "Social network", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(14, "Person", "", attr_attribute_category.id))
        session.add(AttributeEnumREVe46b55f712f9(15, "Other", "", attr_attribute_category.id))
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="MISP Attribute Type").first():
        logger.info("Adding default MISP Attribute Type attribute.")
        attr_attribute_type = AttributeREVe46b55f712f9(
            "MISP Attribute Type",
            "Combo box for MISP attribute type",
            AttributeTypeREVe46b55f712f9.ENUM,
            None,
            None,
            None,
        )
        session.add(attr_attribute_type)
        session.commit()
        for index, value in enumerate(MISP_ATTRIBUTE_TYPES):
            session.add(AttributeEnumREVe46b55f712f9(index, value, "", attr_attribute_type.id))
        session.commit()

    if not session.query(AttributeREVe46b55f712f9).filter_by(name="MISP Attribute Distribution").first():
        logger.info("Adding default MISP Attribute Distribution attribute.")
        attr_attribute_distribution = AttributeREVe46b55f712f9(
            "MISP Attribute Distribution",
            "Combo box for MISP attribute type",
            AttributeTypeREVe46b55f712f9.ENUM,
            None,
            None,
            None,
        )
        session.add(attr_attribute_distribution)
        session.commit()
        session.add(AttributeEnumREVe46b55f712f9(0, "Your organisation only", "", attr_attribute_distribution.id))
        session.add(AttributeEnumREVe46b55f712f9(1, "This community only", "", attr_attribute_distribution.id))
        session.add(AttributeEnumREVe46b55f712f9(2, "Connected communities", "", attr_attribute_distribution.id))
        session.add(AttributeEnumREVe46b55f712f9(3, "All communities", "", attr_attribute_distribution.id))
        session.add(AttributeEnumREVe46b55f712f9(4, "Inherit event", "", attr_attribute_distribution.id))
        session.commit()


def _add_vulnerability_report_type(session: orm.Session) -> None:
    """Add the Vulnerability Report type with its attribute groups unless it exists."""
    if not session.query(ReportItemTypeREVe46b55f712f9).filter_by(title="Vulnerability Report").first():
        logger.info("Adding default Vulnerability report type.")
        report_item_type = ReportItemTypeREVe46b55f712f9("Vulnerability Report", "Basic report type")
        session.add(report_item_type)
        session.commit()

        group1 = AttributeGroupREVe46b55f712f9("Vulnerability", "", None, None, 0, report_item_type.id)
        session.add(group1)
        group2 = AttributeGroupREVe46b55f712f9("Identify and Act", "", None, None, 0, report_item_type.id)
        session.add(group2)
        group3 = AttributeGroupREVe46b55f712f9("Resources", "", None, None, 0, report_item_type.id)
        session.add(group3)
        session.commit()

        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "CVSS",
                "",
                0,
                1,
                1,
                group1.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="CVSS").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "TLP",
                "",
                1,
                1,
                1,
                group1.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="TLP").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Confidentiality",
                "",
                2,
                1,
                1,
                group1.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Confidentiality").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Description",
                "",
                3,
                1,
                1,
                group1.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text Area").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Exposure Date",
                "",
                4,
                1,
                1,
                group1.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Date").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Update Date",
                "",
                5,
                1,
                1,
                group1.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Date").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "CVE",
                "",
                6,
                0,
                1000,
                group1.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="CVE").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Impact",
                "",
                7,
                0,
                1000,
                group1.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Impact").first().id,
            ),
        )
        session.commit()

        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Affected systems",
                "",
                0,
                0,
                1000,
                group2.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="CPE").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "IOC",
                "",
                1,
                0,
                1000,
                group2.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Recommendations",
                "",
                2,
                1,
                1,
                group2.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text Area").first().id,
            ),
        )
        session.commit()

        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Links",
                "",
                0,
                0,
                1000,
                group3.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.commit()


def _add_misp_report_type(session: orm.Session) -> None:
    """Add the MISP Report type with its attribute groups unless it exists."""
    if not session.query(ReportItemTypeREVe46b55f712f9).filter_by(title="MISP Report").first():
        logger.info("Adding default MISP report type.")
        report_item_type = ReportItemTypeREVe46b55f712f9("MISP Report", "MISP report type")
        session.add(report_item_type)
        session.commit()

        group4 = AttributeGroupREVe46b55f712f9("Event", "", None, None, 0, report_item_type.id)
        session.add(group4)
        group5 = AttributeGroupREVe46b55f712f9("Attribute", "", None, None, 0, report_item_type.id)
        session.add(group5)
        session.commit()

        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Event distribution",
                "",
                0,
                1,
                1,
                group4.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Event threat level",
                "",
                1,
                1,
                1,
                group4.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Event analysis",
                "",
                2,
                1,
                1,
                group4.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Event info",
                "",
                2,
                1,
                1,
                group4.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.commit()

        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Attribute category",
                "",
                0,
                1,
                1,
                group5.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Attribute type",
                "",
                1,
                1,
                1,
                group5.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Attribute distribution",
                "",
                2,
                1,
                1,
                group5.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Attribute value",
                "",
                3,
                1,
                1,
                group5.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text Area").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Attribute contextual comment",
                "",
                4,
                1,
                1,
                group5.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Text").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Attribute additional information",
                "",
                5,
                1,
                1,
                group5.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Additional Data").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "First seen date",
                "",
                6,
                1,
                1,
                group5.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Date").first().id,
            ),
        )
        session.add(
            AttributeGroupItemREVe46b55f712f9(
                "Last seen date",
                "",
                7,
                1,
                1,
                group5.id,
                session.query(AttributeREVe46b55f712f9).filter_by(name="Date").first().id,
            ),
        )
        session.commit()


def upgrade() -> None:
    """Add the default Admin role, attributes and report item types that are missing."""
    bind = op.get_bind()
    session = orm.Session(bind=bind)

    _add_admin_role(session)
    _add_basic_attributes(session)
    _add_misp_attributes(session)
    _add_vulnerability_report_type(session)
    _add_misp_report_type(session)


def downgrade() -> None:
    """Nothing to undo: the default data is kept."""
