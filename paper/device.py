from dataclasses import dataclass
from threading import Lock

from paper.feed import begin_feed, record_press
from paper.impressions import read_action_result, record_landing
from paper.jams import has_open_jam, open_jam
from paper.trays import clip_in_tray


class LandingReplyLost(RuntimeError):
    pass


@dataclass(frozen=True)
class FeedPlan:
    stop_at: str | None = None
    drop_reply: bool = False
    jam_at_exit: bool = False
    clip: str | None = None


class PaperControls:
    def __init__(self):
        self._lock = Lock()
        self._plans = {}
        self._paused = set()
        self._clearances = {}

    def configure(self, request_id, *, stop_at=None, drop_reply=False, jam_at_exit=False, clip=None):
        if stop_at not in (None, 'fed', 'pressed') or (stop_at and jam_at_exit):
            raise ValueError('invalid_feed_plan')
        if clip is not None and (not isinstance(clip, str) or not clip.strip()):
            raise ValueError('invalid_clip')
        with self._lock:
            self._plans[request_id] = FeedPlan(stop_at, drop_reply, jam_at_exit, clip)

    def plan_for(self, request_id):
        with self._lock:
            return self._plans.get(request_id, FeedPlan())

    def pause_query(self, request_id, paused=True):
        with self._lock:
            if paused:
                self._paused.add(request_id)
            else:
                self._paused.discard(request_id)

    def query_paused(self, request_id):
        with self._lock:
            return request_id in self._paused

    def stage_clearance(self, jam_id, disposition, movement='keep'):
        if disposition not in ('shuffle', 'land', 'discard'):
            raise ValueError('invalid_clearance')
        if movement not in ('keep', 'reverse', 'rotate'):
            raise ValueError('invalid_tray_movement')
        with self._lock:
            self._clearances[jam_id] = disposition, movement

    def clearance_for(self, jam_id):
        with self._lock:
            return self._clearances.get(jam_id)


def actuate_sheet(workspace, controls, request_id, action_id, page, *, mark=None, tray_id='main'):
    plan = controls.plan_for(request_id)
    with workspace.open('paper', write=True) as connection:
        previous = read_action_result(connection, action_id)
        if previous['status'] != 'not_started':
            return previous
        if has_open_jam(connection, tray_id):
            return {'action_id': action_id, 'status': 'pending'}
        if plan.clip is not None and clip_in_tray(connection, plan.clip):
            raise ValueError('clip_in_use')
        begin_feed(connection, action_id, tray_id, page, plan.clip)
        if plan.stop_at != 'fed':
            record_press(connection, action_id, mark)
        if plan.stop_at is not None:
            open_jam(connection, action_id)
            return {'action_id': action_id, 'status': 'pending'}
        outcome = record_landing(connection, action_id)
        if plan.jam_at_exit:
            open_jam(connection, action_id)
    if plan.drop_reply:
        raise LandingReplyLost(action_id)
    return outcome
