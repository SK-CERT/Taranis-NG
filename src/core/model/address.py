"""Address model."""

from __future__ import annotations

from managers.db_manager import db
from marshmallow import post_load
from shared.schema.address import AddressSchema


class NewAddressSchema(AddressSchema):
    """Schema for loading an address into an Address object."""

    @post_load
    def make(self, data: dict, **kwargs) -> Address:  # noqa: ANN003, ARG002 - marshmallow passes many/partial to post_load hooks
        """Create an address.

        Args:
            data (dict): Address data.
            **kwargs: Extra arguments marshmallow passes to post_load hooks.

        Returns:
            Address: New address.
        """
        return Address(**data)


class Address(db.Model):
    """Postal address of an organization.

    Attributes:
        id (int): The ID of the address.
        street (str): The street.
        city (str): The city.
        zip (str): The postal code.
        country (str): The country.
    """

    id = db.Column(db.Integer, primary_key=True)

    street = db.Column(db.String())
    city = db.Column(db.String())
    zip = db.Column(db.String())
    country = db.Column(db.String())

    def __init__(self, street: str | None, city: str | None, zip: str | None, country: str | None) -> None:  # noqa: A002 - the schema field marshmallow unpacks into the constructor
        """Initialize an address.

        Args:
            street (str | None): The street.
            city (str | None): The city.
            zip (str | None): The postal code.
            country (str | None): The country.
        """
        self.id = None
        self.street = street
        self.city = city
        self.zip = zip
        self.country = country
