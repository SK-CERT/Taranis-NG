"""Module for Asset model."""

import uuid
from typing import TYPE_CHECKING, Any

from managers.db_manager import db
from marshmallow import fields, post_load
from model.notification_template import NotificationTemplate
from model.report_item import ReportItem
from model.user import User
from shared.schema.asset import AssetCpeSchema, AssetGroupPresentationSchema, AssetGroupSchema, AssetPresentationSchema, AssetSchema
from shared.schema.notification_template import NotificationTemplateIdSchema
from shared.schema.user import UserIdSchema
from sqlalchemy import or_, orm, text

if TYPE_CHECKING:
    from model.organization import Organization
    from shared.schema.notification_template import NotificationTemplateId
    from shared.schema.user import UserId


class NewAssetCpeSchema(AssetCpeSchema):
    """A schema class for creating a new AssetCpe object.

    This schema inherits from the AssetCpeSchema class and provides a method
    for creating an AssetCpe object from the given data.

    Attributes:
        data (dict): The data used to create the AssetCpe object.

    Returns:
        AssetCpe: The created AssetCpe object.
    """

    @post_load
    def make(self, data: dict, **kwargs) -> "AssetCpe":  # noqa: ANN003, ARG002 - marshmallow passes many/partial to post_load hooks
        """Use decorator to create an instance of the AssetCpe class from the provided data.

        Args:
            data (dict): A dictionary containing the data to initialize the AssetCpe instance.
            **kwargs: Extra arguments marshmallow passes to post_load hooks.

        Returns:
            AssetCpe: An instance of the AssetCpe class initialized with the provided data.
        """
        return AssetCpe(**data)


class AssetCpe(db.Model):
    """Represents an AssetCpe object.

    Attributes:
        id (int): The unique identifier of the AssetCpe.
        value (str): The value of the AssetCpe.
        asset_id (int): The foreign key referencing the associated Asset object.
    """

    id = db.Column(db.Integer, primary_key=True)
    value = db.Column(db.String())
    asset_id = db.Column(db.Integer, db.ForeignKey("asset.id"))

    def __init__(self, value: str) -> None:
        """Initialize a new instance of the AssetCpe class."""
        self.id = None
        self.value = value


class NewAssetSchema(AssetSchema):
    """Schema for creating a new asset.

    Attributes:
        asset_cpes (List[NewAssetCpeSchema]): A list of nested schemas for asset CPES.
    """

    asset_cpes = fields.Nested(NewAssetCpeSchema, many=True)

    @post_load
    def make(self, data: dict, **kwargs) -> "Asset":  # noqa: ANN003, ARG002 - marshmallow passes many/partial to post_load hooks
        """Post-load method that creates an Asset instance from the given data.

        Args:
            data (dict): The data to create the Asset instance from.
            **kwargs: Extra arguments marshmallow passes to post_load hooks.

        Returns:
            Asset: The created Asset instance.
        """
        return Asset(**data)


class Asset(db.Model):
    """Represents an asset in the system.

    Attributes:
        id (int): The unique identifier of the asset.
        name (str): The name of the asset.
        serial (str): The serial number of the asset.
        description (str): The description of the asset.
        asset_group_id (str): The ID of the asset group that the asset belongs to.
        asset_group (AssetGroup): The asset group that the asset belongs to.
        asset_cpes (list[AssetCpe]): The list of asset CPEs associated with the asset.
        vulnerabilities (list[AssetVulnerability]): The list of vulnerabilities associated with the asset.
        vulnerabilities_count (int): The count of vulnerabilities associated with the asset.
    """

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(), nullable=False)
    serial = db.Column(db.String())
    description = db.Column(db.String())

    asset_group_id = db.Column(db.String, db.ForeignKey("asset_group.id"))
    asset_group = db.relationship("AssetGroup")
    asset_cpes = db.relationship("AssetCpe", cascade="all, delete-orphan")
    vulnerabilities = db.relationship("AssetVulnerability", cascade="all, delete-orphan")
    vulnerabilities_count = db.Column(db.Integer, default=0)

    def __init__(
        self,
        id: int | None,  # noqa: A002, ARG002 - the schema field marshmallow unpacks into the constructor
        name: str,
        serial: str | None,
        description: str | None,
        asset_group_id: str | None,
        asset_cpes: list[AssetCpe],
    ) -> None:
        """Initialize a new instance of the Asset class."""
        self.id = None
        self.name = name
        self.serial = serial
        self.description = description
        self.asset_group_id = asset_group_id
        self.asset_cpes = asset_cpes
        self.title = ""
        self.subtitle = ""
        self.tag = ""

    @orm.reconstructor
    def reconstruct(self) -> None:
        """Fill the presentation fields of an asset loaded from the database."""
        self.title = self.name
        self.subtitle = self.description
        self.tag = "mdi-laptop"

    @classmethod
    def get_by_cpe(cls, cpes: list[str]) -> "list[Asset | None]":
        """Get assets by Common Platform Enumeration (CPE).

        Args:
            cpes (list[str]): A list of CPE values.

        Returns:
            list[Asset | None]: A list of assets matching the given CPE values.
        """
        if len(cpes) > 0:
            query_string = "SELECT DISTINCT asset_id FROM asset_cpe WHERE value LIKE ANY(:cpes) OR {}"
            params = {"cpes": cpes}
            inner_query = ""
            for i in range(len(cpes)):
                if i > 0:
                    inner_query += " OR "
                param = "cpe" + str(i)
                inner_query += ":" + param + " LIKE value"
                params[param] = cpes[i]

            result = db.session.execute(text(query_string.format(inner_query)), params)
            asset_ids = [row[0] for row in result]

            return [db.session.get(cls, pk) for pk in asset_ids]
        return []

    @classmethod
    def remove_vulnerability(cls, report_item_id: int) -> None:
        """Remove a vulnerability from the asset.

        Args:
            report_item_id (int): The ID of the report item associated with the vulnerability.
        """
        vulnerabilities = AssetVulnerability.get_by_report(report_item_id)
        for vulnerability in vulnerabilities:
            vulnerability.asset.vulnerabilities_count -= 1
            db.session.delete(vulnerability)

    def add_vulnerability(self, report_item: ReportItem) -> None:
        """Add a vulnerability to the asset.

        Args:
            report_item (ReportItem): The report item representing the vulnerability.
        """
        for vulnerability in self.vulnerabilities:
            if vulnerability.report_item.id == report_item.id:
                return

        vulnerability = AssetVulnerability(self.id, report_item.id)
        db.session.add(vulnerability)
        self.vulnerabilities_count += 1

    def update_vulnerabilities(self) -> None:
        """Update the vulnerabilities associated with the asset."""
        cpes = [cpe.value for cpe in self.asset_cpes]

        report_item_ids = ReportItem.get_by_cpe(cpes)

        solved = [vulnerability.report_item_id for vulnerability in self.vulnerabilities if vulnerability.solved is True]

        self.vulnerabilities = []
        self.vulnerabilities_count = 0
        for report_item_id in report_item_ids:
            vulnerability = AssetVulnerability(self.id, report_item_id)
            if report_item_id in solved:
                vulnerability.solved = True
            else:
                self.vulnerabilities_count += 1
            self.vulnerabilities.append(vulnerability)

    @classmethod
    def solve_vulnerability(cls, user: User, _group_id: str, asset_id: int, report_item_id: int, solved: bool) -> None:
        """Solves a vulnerability for a specific asset.

        Access is checked against the asset's own group, so the group of the request URL is not used.

        Args:
            user (User): The user performing the action.
            _group_id (str): The ID of the asset group from the request URL (unused).
            asset_id (int): The ID of the asset.
            report_item_id (int): The ID of the report item.
            solved (bool): Indicates whether the vulnerability is solved or not.
        """
        asset = db.session.get(cls, asset_id)
        if AssetGroup.access_allowed(user, asset.asset_group_id):
            for vulnerability in asset.vulnerabilities:
                if vulnerability.report_item_id == report_item_id:
                    if solved is not vulnerability.solved:
                        if solved is True:
                            asset.vulnerabilities_count -= 1
                        else:
                            asset.vulnerabilities_count += 1
                    vulnerability.solved = solved
                    db.session.commit()
                    return

    @classmethod
    def get(cls, group_id: str, search: str | None, sort: str | None, vulnerable: str | None) -> "tuple[list[Asset], int]":
        """Retrieve assets based on the provided parameters.

        Args:
            group_id (str): The ID of the asset group.
            search (str | None): The search string to filter assets by name, description, serial, or CPE value.
            sort (str | None): The sorting option for the assets. Can be "ALPHABETICAL" or "VULNERABILITIES_COUNT".
            vulnerable (str | None): Flag to filter assets by vulnerability count. Can be "true" or None.

        Returns:
            tuple[list[Asset], int]: The assets that match the provided parameters, and their total count.
        """
        query = cls.query.filter(Asset.asset_group_id == group_id)

        if vulnerable == "true":
            query = query.filter(Asset.vulnerabilities_count > 0)

        if search is not None:
            search_string = f"%{search}%"
            query = query.join(AssetCpe, Asset.id == AssetCpe.asset_id).filter(
                or_(
                    Asset.name.ilike(search_string),
                    Asset.description.ilike(search_string),
                    Asset.serial.ilike(search_string),
                    AssetCpe.value.ilike(search_string),
                ),
            )

        if sort is not None:
            query = query.order_by(db.asc(Asset.name)) if sort == "ALPHABETICAL" else query.order_by(db.desc(Asset.vulnerabilities_count))

        return query.all(), query.count()

    @classmethod
    def get_all_json(
        cls,
        user: User,
        group_id: str,
        search: str | None,
        sort: str | None,
        vulnerable: str | None,
    ) -> dict[str, Any] | None:
        """Get all assets in JSON format.

        Args:
            user (User): The user object.
            group_id (str): The ID of the asset group.
            search (str | None): The search query for filtering assets.
            sort (str | None): The sorting criteria for assets.
            vulnerable (str | None): "true" to include only vulnerable assets.

        Returns:
            dict[str, Any] | None: The total count of assets and a list of asset items in JSON format,
                or None when the user has no access to the group.
        """
        if AssetGroup.access_allowed(user, group_id):
            assets, count = cls.get(group_id, search, sort, vulnerable)
            asset_schema = AssetPresentationSchema(many=True)
            items = asset_schema.dump(assets)
            return {"total_count": count, "items": items}
        return None

    @classmethod
    def add(cls, user: User, group_id: str, data: dict) -> None:
        """Add a new asset to the database.

        Args:
            user (User): The user adding the asset.
            group_id (str): The ID of the asset group to which the asset belongs.
            data (dict): The data of the asset to be added.
        """
        schema = NewAssetSchema()
        asset = schema.load(data)
        asset.asset_group_id = group_id
        if AssetGroup.access_allowed(user, group_id):
            db.session.add(asset)
            asset.update_vulnerabilities()
            db.session.commit()

    @classmethod
    def update(cls, user: User, _group_id: str, asset_id: int, data: dict) -> None:
        """Update an asset with the provided data.

        Access is checked against the asset's own group, so the group of the request URL is not used.

        Args:
            user (User): The user performing the update.
            _group_id (str): The ID of the asset group from the request URL (unused).
            asset_id (int): The ID of the asset to update.
            data (dict): The data to update the asset with.
        """
        asset = db.session.get(cls, asset_id)
        if AssetGroup.access_allowed(user, asset.asset_group_id):
            schema = NewAssetSchema()
            updated_asset = schema.load(data)
            asset.name = updated_asset.name
            asset.serial = updated_asset.serial
            asset.description = updated_asset.description
            asset.asset_cpes = updated_asset.asset_cpes
            asset.update_vulnerabilities()
            db.session.commit()

    @classmethod
    def delete(cls, user: User, _group_id: str, asset_id: int) -> None:
        """Delete an asset.

        Access is checked against the asset's own group, so the group of the request URL is not used.

        Args:
            user (User): The user performing the delete operation.
            _group_id (str): The ID of the asset group from the request URL (unused).
            asset_id (int): The ID of the asset to be deleted.
        """
        asset = db.session.get(cls, asset_id)
        if AssetGroup.access_allowed(user, asset.asset_group_id):
            db.session.delete(asset)
            db.session.commit()


class AssetVulnerability(db.Model):
    """Represents a vulnerability associated with an asset.

    Attributes:
        id (int): The unique identifier of the vulnerability.
        solved (bool): Indicates whether the vulnerability has been solved or not.
        asset_id (int): The ID of the asset associated with the vulnerability.
        report_item_id (int): The ID of the report item associated with the vulnerability.
        report_item (ReportItem): The report item associated with the vulnerability.
    """

    id = db.Column(db.Integer, primary_key=True)
    solved = db.Column(db.Boolean, default=False)
    asset_id = db.Column(db.Integer, db.ForeignKey("asset.id"))
    report_item_id = db.Column(db.Integer, db.ForeignKey("report_item.id"))
    report_item = db.relationship("ReportItem")

    def __init__(self, asset_id: int | None, report_item_id: int) -> None:
        """Initialize a new instance of the AssetVulnerability class."""
        self.id = None
        self.asset_id = asset_id
        self.report_item_id = report_item_id

    @classmethod
    def get_by_report(cls, report_id: int) -> "list[AssetVulnerability]":
        """Get asset vulnerabilities by report ID.

        Args:
            report_id (int): The ID of the report.

        Returns:
            list[AssetVulnerability]: The asset vulnerabilities associated with the given report ID.
        """
        return cls.query.filter_by(report_item_id=report_id).all()


class NewAssetGroupGroupSchema(AssetGroupSchema):
    """Schema for creating a new asset group with additional fields.

    Attributes:
        users (list): A list of user IDs associated with the asset group.
        templates (list): A list of notification template IDs associated with the asset group.

    Returns:
        AssetGroup: An instance of the AssetGroup class.
    """

    users = fields.Nested(UserIdSchema, many=True)
    templates = fields.Nested(NotificationTemplateIdSchema, many=True)

    @post_load
    def make(self, data: dict, **kwargs) -> "AssetGroup":  # noqa: ANN003, ARG002 - marshmallow passes many/partial to post_load hooks
        """Use decorator to create an instance of the AssetGroup class from the provided data.

        Args:
            data (dict): A dictionary containing the data to initialize the AssetGroup instance.
            **kwargs: Extra arguments marshmallow passes to post_load hooks.

        Returns:
            AssetGroup: An instance of the AssetGroup class.
        """
        return AssetGroup(**data)


class AssetGroup(db.Model):
    """AssetGroup class represents a group of assets in the system.

    Attributes:
        id (str): The unique identifier of the asset group.
        name (str): The name of the asset group.
        description (str): The description of the asset group.
        templates (list): The list of notification templates associated with the asset group.
        organizations (list): The list of organizations associated with the asset group.
        users (list): The list of users associated with the asset group.
        title (str): The title of the asset group.
        subtitle (str): The subtitle of the asset group.
        tag (str): The tag of the asset group.
    """

    id = db.Column(db.String(64), primary_key=True)
    name = db.Column(db.String(), nullable=False)
    description = db.Column(db.String())

    templates = db.relationship("NotificationTemplate", secondary="asset_group_notification_template")

    organizations = db.relationship("Organization", secondary="asset_group_organization")
    users = db.relationship("User", secondary="asset_group_user")

    def __init__(
        self,
        id: str | None,  # noqa: A002, ARG002 - the schema field marshmallow unpacks into the constructor
        name: str,
        description: str | None,
        users: "list[UserId]",
        templates: "list[NotificationTemplateId]",
    ) -> None:
        """Initialize an instance of the AssetGroup class."""
        self.id = str(uuid.uuid4())
        self.name = name
        self.description = description
        self.organizations = []
        self.users = []
        for user in users:
            self.users.append(User.find_by_id(user.id))

        self.templates = []
        for template in templates:
            self.templates.append(NotificationTemplate.find(template.id))

        self.title = ""
        self.subtitle = ""
        self.tag = ""

    @orm.reconstructor
    def reconstruct(self) -> None:
        """Reconstruct the asset group object."""
        self.title = self.name
        self.subtitle = self.description
        self.tag = "mdi-folder-multiple"

    @classmethod
    def find(cls, group_id: str) -> "AssetGroup | None":
        """Find an asset group by its ID.

        Args:
            group_id (str): The ID of the asset group to find.

        Returns:
            AssetGroup | None: The asset group with the specified ID.
        """
        return db.session.get(cls, group_id)

    @classmethod
    def access_allowed(cls, user: User, group_id: str) -> bool:
        """Check if the access is allowed for a user in a specific group.

        Args:
            user (User): The user object representing the user.
            group_id (str): The ID of the group to check access for.

        Returns:
            bool: True if the access is allowed, False otherwise.
        """
        group = db.session.get(cls, group_id)
        return any(org in user.organizations for org in group.organizations)

    @classmethod
    def get(cls, search: str | None, organization: "Organization | None") -> "tuple[list[AssetGroup], int]":
        """Get asset groups based on search criteria and organization.

        Args:
            search (str | None): A string representing the search criteria.
            organization (Organization | None): An organization object to filter the asset groups by.

        Returns:
            tuple[list[AssetGroup], int]: The asset groups and their count.
        """
        query = cls.query

        if organization is not None:
            query = query.join(AssetGroupOrganization, AssetGroup.id == AssetGroupOrganization.asset_group_id)

        if search is not None:
            search_string = f"%{search}%"
            query = query.filter(or_(AssetGroup.name.ilike(search_string), AssetGroup.description.ilike(search_string)))

        return query.order_by(db.asc(AssetGroup.name)).all(), query.count()

    @classmethod
    def get_all_json(cls, user: User, search: str | None) -> dict[str, Any]:
        """Get all asset groups in JSON format.

        Args:
            user (User): The user object.
            search (str | None): The search query.

        Returns:
            dict[str, Any]: A dictionary containing the total count of assets and a list of asset groups in JSON format.
        """
        if user.organizations:
            groups, count = cls.get(search, user.organizations[0])
        else:
            return {"total_count": 0, "items": []}
        permissions = user.get_permissions()
        if "MY_ASSETS_CONFIG" not in permissions:
            for group in groups[:]:
                if len(group.users) > 0:
                    found = False
                    for accessed_user in group.users:
                        if accessed_user.id == user.id:
                            found = True
                            break

                    if found is False:
                        groups.remove(group)
                        count -= 1

        group_schema = AssetGroupPresentationSchema(many=True)
        return {"total_count": count, "items": group_schema.dump(groups)}

    @classmethod
    def add(cls, user: User, data: dict) -> None:
        """Add a new asset group to the database.

        Args:
            user (User): The user object representing the user adding the asset group.
            data (dict): The data containing the information for the new asset group.
        """
        new_group_schema = NewAssetGroupGroupSchema()
        group = new_group_schema.load(data)
        group.organizations = user.organizations
        for added_user in group.users[:]:
            if not any(org in added_user.organizations for org in group.organizations):
                group.users.remove(added_user)

        for added_template in group.templates[:]:
            if not any(org in added_template.organizations for org in group.organizations):
                group.temlates.remove(added_template)

        db.session.add(group)
        db.session.commit()

    @classmethod
    def delete(cls, user: User, group_id: str) -> None:
        """Delete a group if the user belongs to any of the organizations associated with the group.

        Args:
            user (User): The user object.
            group_id (str): The ID of the group to be deleted.
        """
        group = db.session.get(cls, group_id)
        if any(org in user.organizations for org in group.organizations):
            db.session.delete(group)
            db.session.commit()

    @classmethod
    def update(cls, user: User, group_id: str, data: dict) -> None:
        """Update an asset group with the provided data.

        Args:
            user (User): The user performing the update.
            group_id (str): The ID of the asset group to update.
            data (dict): The data to update the asset group with.
        """
        new_group_schema = NewAssetGroupGroupSchema()
        updated_group = new_group_schema.load(data)
        group = db.session.get(cls, group_id)
        if any(org in user.organizations for org in group.organizations):
            group.name = updated_group.name
            group.description = updated_group.description
            group.users = []
            for added_user in updated_group.users:
                if any(org in added_user.organizations for org in group.organizations):
                    group.users.append(added_user)

            group.templates = []
            for added_template in updated_group.templates:
                if any(org in added_template.organizations for org in group.organizations):
                    group.templates.append(added_template)

            db.session.commit()


class AssetGroupOrganization(db.Model):
    """AssetGroupOrganization represents the relationship between an asset group and an organization.

    Attributes:
        asset_group_id (str): The ID of the asset group.
        organization_id (int): The ID of the organization.
    """

    asset_group_id = db.Column(db.String, db.ForeignKey("asset_group.id"), primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey("organization.id"), primary_key=True)


class AssetGroupUser(db.Model):
    """AssetGroupUser model represents the association between an AssetGroup and a User.

    Attributes:
        asset_group_id (str): The ID of the associated AssetGroup.
        user_id (int): The ID of the associated User.
    """

    asset_group_id = db.Column(db.String, db.ForeignKey("asset_group.id"), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)


class AssetGroupNotificationTemplate(db.Model):
    """AssetGroupNotificationTemplate model represents the association between an Asset Group and a Notification Template.

    Attributes:
        asset_group_id (str): The ID of the associated Asset Group.
        notification_template_id (int): The ID of the associated Notification Template.
    """

    asset_group_id = db.Column(db.String, db.ForeignKey("asset_group.id"), primary_key=True)
    notification_template_id = db.Column(db.Integer, db.ForeignKey("notification_template.id"), primary_key=True)
