"""Asset Manager to handle asset-related operations."""

import threading
from http import HTTPStatus

from managers.db_manager import db
from managers.log_manager import logger
from model.asset import Asset
from model.publishing_channel import PublishingChannel
from model.state import StateEnum, StateManager
from remote.publishers_api import PublishersApi
from shared.schema.publisher import PublisherInput, PublisherInputSchema


def remove_vulnerability(report_item_id: int) -> None:
    """Remove vulnerability from assets."""
    Asset.remove_vulnerability(report_item_id)
    db.session.commit()


def _notifications(publishing_channel: PublishingChannel, notification_groups: set) -> list[tuple[str, str, dict]]:
    """What telling the asset groups takes, as plain data: one mail per notification template of each group.

    Read while the request still has its application context. The thread that sends has none, so
    it can load nothing: not a group's templates, not a template's recipients, and not the
    channel's publisher and node either, which is why the publisher input is built here (as
    ``publishers_manager.publish`` builds it for a message without a presenter) and not there.

    Args:
        publishing_channel (PublishingChannel): The channel used for notifications.
        notification_groups (set): The asset groups to tell.

    Returns:
        list[tuple[str, str, dict]]: Per mail, the publishers node's URL, its key and the publisher input.
    """
    publisher = publishing_channel.publisher
    node = publisher.node
    notifications = []
    for notification_group in notification_groups:
        for template in notification_group.templates:
            recipients = [recipient.email for recipient in template.recipients]
            if not recipients:
                # Nobody to tell. Sent without recipients, the mail would go to the channel's own one.
                continue
            publisher_input = PublisherInput(
                publishing_channel.name,
                publisher.type,
                publishing_channel.parameter_values,
                None,
                None,
                template.message_title,
                template.message_body,
                recipients,
                None,
            )
            notifications.append((node.api_url, node.api_key, PublisherInputSchema().dump(publisher_input)))
    return notifications


def _send_notifications(notifications: list[tuple[str, str, dict]]) -> None:
    """Hand each mail to the publishers node.

    Runs on its own thread, without an application context: it works on plain data only. A mail
    that cannot be sent is logged and does not stop the others.

    Args:
        notifications (list[tuple[str, str, dict]]): As :func:`_notifications` returns them.
    """
    for api_url, api_key, publisher_input in notifications:
        try:
            result, status = PublishersApi(api_url, api_key).publish(publisher_input)
        except Exception as error:
            logger.error(f"My Assets: a notification could not be sent: {error}")
            continue
        if status != HTTPStatus.OK:
            logger.error(f"My Assets: a notification was refused by the publishers node ({status}): {result}")


def report_item_changed(report_item: object) -> None:
    """Handle report item changes."""
    if StateManager.is_this_state_same_as(report_item.state_id, StateEnum.COMPLETED):
        cpes = [cpe.value for cpe in report_item.report_item_cpes]

        assets = Asset.get_by_cpe(cpes)

        notification_groups = set()

        for asset in assets:
            # A group is told once, when the report is first linked to one of its assets: every
            # later save of the completed report comes here again. A new link is one more
            # vulnerability on the asset's count.
            linked_before = asset.vulnerabilities_count
            asset.add_vulnerability(report_item)
            if asset.vulnerabilities_count != linked_before and asset.asset_group is not None:
                notification_groups.add(asset.asset_group)

        db.session.commit()

        if not notification_groups:
            return
        publishing_channel = PublishingChannel.find_for_notifications()
        if publishing_channel is not None:
            try:
                notifications = _notifications(publishing_channel, notification_groups)
            except Exception:
                # The report is saved and linked; a notification that cannot be put together must not fail the save.
                logger.exception(f"My Assets: the notifications about report item {report_item.id} could not be prepared")
                return
            if notifications:
                notification_thread = threading.Thread(target=_send_notifications, args=(notifications,))
                notification_thread.start()
