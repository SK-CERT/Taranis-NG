"""Bot model."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from managers.db_manager import db
from marshmallow import fields, post_load
from model.parameter import NewParameterSchema
from shared.schema.bot import BotSchema

if TYPE_CHECKING:
    from model.parameter import Parameter


class NewBotSchema(BotSchema):
    """New bot schema.

    Attributes:
        parameters: List of parameters
    """

    parameters = fields.List(fields.Nested(NewParameterSchema))

    @post_load
    def make(self, data: dict, **kwargs) -> Bot:  # noqa: ANN003, ARG002 - marshmallow passes many/partial to post_load hooks
        """Create a new bot.

        Args:
            data (dict): Bot data.
            **kwargs: Extra arguments marshmallow passes to post_load hooks.

        Returns:
            Bot: New bot.
        """
        return Bot(**data)


class Bot(db.Model):
    """Bot model: one bot of a bots node.

    Attributes:
        id: Bot GUID
        name: Bot name
        description: Bot description
        type: Bot type
        parameters: List of parameters
        node_id: Bots node GUID
        node: Bots node
        presets: The bot presets using this bot
    """

    id = db.Column(db.String(64), primary_key=True)
    name = db.Column(db.String(), nullable=False)
    description = db.Column(db.String())

    type = db.Column(db.String(64), nullable=False)

    parameters = db.relationship("Parameter", secondary="bot_parameter")

    node_id = db.Column(db.String, db.ForeignKey("bots_node.id"))
    node = db.relationship("BotsNode", back_populates="bots")

    presets = db.relationship("BotPreset", back_populates="bot")

    def __init__(self, name: str, description: str, type: str, parameters: list[Parameter]) -> None:  # noqa: A002 - the schema field marshmallow unpacks into the constructor
        """Initialize bot."""
        self.id = str(uuid.uuid4())
        self.name = name
        self.description = description
        self.type = type
        self.parameters = parameters

    @classmethod
    def create_all(cls, bots_data: list[dict]) -> list[Bot]:
        """Create bots from their data.

        Args:
            bots_data (list[dict]): Bots data.

        Returns:
            list[Bot]: New bots.
        """
        new_bot_schema = NewBotSchema(many=True)
        return new_bot_schema.load(bots_data)


class BotParameter(db.Model):
    """Bot parameter model.

    Attributes:
        bot_id: Bot GUID
        parameter_id: Parameter id
    """

    bot_id = db.Column(db.String, db.ForeignKey("bot.id"), primary_key=True)
    parameter_id = db.Column(db.Integer, db.ForeignKey("parameter.id"), primary_key=True)
