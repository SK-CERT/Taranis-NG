"""Grouping bot."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shared.schema.bot_preset import BotPreset

import json
import re
from http import HTTPStatus

from remote.core_api import CoreApi
from shared.common import ignore_exceptions
from shared.config_bot import ConfigBot

from .base_bot import BaseBot


class GroupingBot(BaseBot):
    """GroupingBot is a bot that processes news items from a specified source group."""

    bot_type = "GROUPING_BOT"

    def __init__(self) -> None:
        """Initialize the class."""
        self.config = ConfigBot().get_config_by_type(self.bot_type)
        self.name = self.config.name
        self.description = self.config.description
        self.parameters = self.config.parameters

    @ignore_exceptions
    def execute(self) -> None:
        """Execute the grouping bot with the given preset.

        Raises:
            Exception: If an error occurs during execution, it is caught and logged.
        """
        try:
            source_group = self.preset.param_key_values["SOURCE_GROUP"]
            regexp = self.preset.param_key_values["REGULAR_EXPRESSION"]
            interval = self.preset.param_key_values["REFRESH_INTERVAL"]

            limit = BaseBot.history(interval)

            data, code = CoreApi.get_news_items_aggregate(source_group, limit)
            if code != HTTPStatus.OK or data is None:
                self.preset.logger.error(
                    f"News items aggregate not received, Code: {code}{', response: ' + str(data) if data is not None else ''}",
                )
                return

            data = json.loads(data)
            if data:
                data_findings = []  # noqa: F841

                for aggregate in data:
                    findings = []

                    for news_item in aggregate["news_items"]:
                        content = news_item["news_item_data"]["content"]

                        analyzed_content = "".join(content).split()
                        analyzed_content = [item.replace(".", "") if item.endswith(".") else item for item in analyzed_content]
                        analyzed_content = [item.replace(",", "") if item.endswith(",") else item for item in analyzed_content]

                        analyzed_content = set(analyzed_content)

                        for element in analyzed_content:
                            finding = re.search("(" + regexp + ")", element)

                            if finding:
                                finding = [news_item["id"], finding.group(1)]
                                findings.append(finding)

                    # NEXT PART OF CODE IS FOR FINDINGS IN ONE AGGREGATE
                    # IT WILL GROUP NEWS_ITEMS TOGETHER FROM ONE AGGREGATE

                    if findings:
                        grouped_ids = []
                        values = {}

                        for k, val in findings:
                            if val in values:
                                grouped = [x for x in grouped_ids if len(x) != 1]
                                x_flat = [k for sublist in grouped for k in sublist]

                                # append(), not extend(): extending by a string adds its characters,
                                # so item 4712 went into the group as the items 4, 7, 1 and 2. And an
                                # item that holds the same value twice is in its group already.
                                if str(k) not in x_flat and str(k) not in grouped_ids[values[val]]:
                                    grouped_ids[values[val]].append(str(k))

                            else:
                                grouped_ids.append([str(k)])
                                values[val] = len(values)

                        grouped_ids = [x for x in grouped_ids if len(x) != 1]

                        marker_set = set()
                        corrected_grouped_ids = []

                        for sublist in grouped_ids:
                            for element in sublist:
                                if element not in marker_set:
                                    marker_set.add(element)
                                else:
                                    break
                            else:
                                corrected_grouped_ids.append(sublist)

                        for sublist in corrected_grouped_ids:
                            items = []

                            for element in sublist:
                                item = {"type": "ITEM", "id": int(element)}
                                items.append(item)

                            data = {"action": "GROUP", "items": items}
                            CoreApi.news_items_grouping(data)

                # NEXT PART OF CODE IS FOR FINDINGS IN ALL AGGREGATES
                # IT WILL GROUP NEWS_ITEMS TOGETHER FROM VARIOUS AGGREGATES

                #     data_findings.append(findings)
                #
                # data_findings = [item for sublist in data_findings for item in sublist]
                #
                # if data_findings:
                #
                #     grouped_ids = []
                #     values = {}
                #
                #     for k, val in data_findings:
                #
                #         if val in values:
                #
                #             grouped = [x for x in grouped_ids if len(x) != 1]
                #             x_flat = [k for sublist in grouped for k in sublist]
                #
                #             if str(k) not in x_flat:
                #
                #                 grouped_ids[values[val]].extend(str(k))
                #
                #         else:
                #             grouped_ids.append([str(k)])
                #             values[val] = len(values)
                #
                #     grouped_ids = [x for x in grouped_ids if len(x) != 1]
                #
                #     marker_set = set()
                #     corrected_grouped_ids = []
                #
                #     for sublist in grouped_ids:
                #         for element in sublist:
                #             if element not in marker_set:
                #                 marker_set.add(element)
                #             else:
                #                 break
                #         else:
                #             corrected_grouped_ids.append(sublist)
                #
                #     for sublist in corrected_grouped_ids:
                #
                #         items = []
                #
                #         for element in sublist:
                #
                #             item = {
                #                 'type': 'ITEM',
                #                 'id': int(element)
                #             }
                #             items.append(item)
                #
                #         data = {
                #             'action': 'GROUP',
                #             'items': items
                #         }
                #         CoreApi.news_items_grouping(data)

        except Exception as error:
            self.preset.logger.exception(f"Grouping failed: {error}")

    def execute_on_event(self, preset: BotPreset, event_type: str, data: dict) -> None:  # noqa: ARG002
        """Execute actions based on the given event.

        Args:
            preset (BotPreset): The preset configuration containing parameter values.
            event_type (str): The type of event that triggered this execution.
            data (dict): Additional data related to the event.

        Raises:
            Exception: If there is an error accessing the parameter values in the preset.
        """
        try:
            source_group = preset.param_key_values["SOURCE_GROUP"]  # noqa: F841
            regexp = preset.param_key_values["REGULAR_EXPRESSION"]  # noqa: F841

        except Exception as error:
            self.preset.logger.exception(f"Execute on event failed: {error}")
