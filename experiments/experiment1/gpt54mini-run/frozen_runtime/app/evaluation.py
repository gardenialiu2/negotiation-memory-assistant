"""Offline, human-matched evaluation; no semantic matching is guessed here."""
from __future__ import annotations

STATUSES = {"unaddressed", "partially_addressed", "addressed"}


def _index(items, label):
    if not isinstance(items, list):
        raise ValueError(f"{label} must be a list")
    result = {}
    for item in items:
        identifier = item.get("id")
        if not isinstance(identifier, str) or not identifier or identifier in result:
            raise ValueError(f"Invalid or duplicate {label} ID: {identifier}")
        result[identifier] = item
    return result


def _metric(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def _checkpoints(items, label):
    return _index([dict(item, id=item.get("checkpoint_id")) for item in items], label)


def _id_list(item, field, label):
    refs = item.get(field, [])
    if not isinstance(refs, list) or any(not isinstance(ref, str) for ref in refs):
        raise ValueError(f"Invalid {field} list in {label}: {refs}")
    return refs


def _speaker(point, transcript):
    """The point's speaker field, or else the one speaker of its evidence turns (None if unclear)."""
    if isinstance(point.get("speaker"), str):
        return point["speaker"]
    speakers = {transcript[ref].get("speaker") for ref in point.get("evidence_ids", [])}
    return speakers.pop() if len(speakers) == 1 else None


def _validate_links(points, agreements, transcript, label):
    """Optional issue links: contests on points, point_ids on agreements. Checks references only."""
    for point in points.values():
        for ref in _id_list(point, "contests", label):
            if ref == point["id"]:
                raise ValueError(f"Point {ref} contests itself in {label}")
            if ref not in points:
                raise ValueError(f"Point {point['id']} contests unknown point {ref} in {label}")
            speaker, other = _speaker(point, transcript), _speaker(points[ref], transcript)
            if speaker is None or other is None:
                raise ValueError(f"Contested points need a known speaker in {label}: {point['id']}, {ref}")
            if speaker == other:
                raise ValueError(f"Point {point['id']} contests {ref} by the same speaker in {label}")
    for agreement in agreements.values():
        for ref in _id_list(agreement, "point_ids", label):
            if ref not in points:
                raise ValueError(f"Agreement {agreement['id']} settles unknown point {ref} in {label}")


def _validate_snapshot(snapshot, allowed, label, transcript):
    points = _index(snapshot.get("points", []), f"{label} points")
    agreements = _index(snapshot.get("agreements", []), f"{label} agreements")
    for collection, is_point in ((points, True), (agreements, False)):
        for item in collection.values():
            if is_point and item.get("status") not in STATUSES:
                raise ValueError(f"Invalid response status in {label}: {item.get('status')}")
            if not is_point and item.get("status", "current") != "current":
                raise ValueError(f"Only current agreements may be scored in {label}")
            if not is_point and not isinstance(item.get("terms"), str):
                raise ValueError(f"Agreement requires specific terms in {label}")
            for field in (("evidence_ids", "response_evidence_ids") if is_point else ("evidence_ids",)):
                refs = item.get(field, [])
                if not isinstance(refs, list) or any(not isinstance(ref, str) for ref in refs):
                    raise ValueError(f"Invalid evidence list in {label}")
                if len(set(refs)) != len(refs) or not set(refs) <= allowed:
                    raise ValueError(f"Duplicate, unknown, or future evidence in {label}: {refs}")
    _validate_links(points, agreements, transcript, label)
    return points, agreements


def _pairs(matches, gold, predicted, label):
    if not isinstance(matches, list):
        raise ValueError(f"{label} matches must be a list")
    seen_gold, seen_predicted = set(), set()
    pairs = []
    for match in matches:
        g, p = match.get("gold_id"), match.get("prediction_id")
        if g not in gold or p not in predicted:
            raise ValueError(f"Unknown ID in {label} matching")
        if g in seen_gold or p in seen_predicted:
            raise ValueError(f"{label} matching must be one-to-one")
        seen_gold.add(g)
        seen_predicted.add(p)
        pairs.append((gold[g], predicted[p]))
    return pairs


def evaluate(data):
    """Score one conversation and model run using explicit reviewed matches.

    Input contains transcript, gold, predictions, matches. Checkpoint sets and
    visible prefixes must agree exactly. Null metric values mean not applicable.
    """
    transcript = _index(data["transcript"], "utterance")
    positions = {key: index for index, key in enumerate(transcript)}
    gold = _checkpoints(data["gold"], "gold checkpoint")
    predictions = _checkpoints(data["predictions"], "prediction checkpoint")
    matches = _checkpoints(data["matches"], "matching checkpoint")
    if not gold or set(gold) != set(predictions) or set(gold) != set(matches):
        raise ValueError("Nonempty, identical checkpoint sets are required")
    outputs = []
    for checkpoint_id, expected in gold.items():
        actual, reviewed = predictions[checkpoint_id], matches[checkpoint_id]
        if reviewed.get("reviewed") is not True:
            raise ValueError("Every checkpoint requires reviewed matching")
        boundary = expected.get("through_utterance_id")
        if boundary not in positions or actual.get("through_utterance_id") != boundary:
            raise ValueError("Checkpoint prefixes must match a known utterance")
        allowed = {key for key, pos in positions.items() if pos <= positions[boundary]}
        gp, ga = _validate_snapshot(expected, allowed, "gold", transcript)
        pp, pa = _validate_snapshot(actual, allowed, "prediction", transcript)
        point_pairs = _pairs(reviewed.get("points", []), gp, pp, "point")
        agreement_pairs = _pairs(reviewed.get("agreements", []), ga, pa, "agreement")
        status_correct = sum(g["status"] == p["status"] for g, p in point_pairs)
        nonclosed = [(g, p) for g, p in point_pairs if g["status"] != "addressed"]
        linked = [(g, p) for g, p in point_pairs if g.get("response_evidence_ids")]
        link_reviews = {m["gold_id"]: m.get("response_link_valid") for m in reviewed.get("points", [])}
        for g, p in linked:
            if not isinstance(link_reviews[g["id"]], bool):
                raise ValueError("Matched points with gold responses require response_link_valid review")
        link_correct = sum(bool(p.get("response_evidence_ids")) and link_reviews[g["id"]] for g, p in linked)
        metrics = {
            "point_precision": _metric(len(point_pairs), len(pp)),
            "point_recall": _metric(len(point_pairs), len(gp)),
            "response_status_accuracy": _metric(status_correct, len(point_pairs)),
            "false_closure_rate": _metric(sum(p["status"] == "addressed" for _, p in nonclosed), len(nonclosed)),
            "response_link_accuracy": _metric(link_correct, len(linked)),
            "agreement_precision": _metric(len(agreement_pairs), len(pa)),
            "agreement_recall": _metric(len(agreement_pairs), len(ga)),
        }
        outputs.append({"checkpoint_id": checkpoint_id, "through_utterance_id": boundary, "metrics": metrics})
    overall = {}
    for name in outputs[0]["metrics"]:
        overall[name] = _metric(sum(row["metrics"][name]["numerator"] for row in outputs),
                                sum(row["metrics"][name]["denominator"] for row in outputs))
    return {"conversation_id": data.get("conversation_id"), "run_id": data.get("run_id"),
            "checkpoint_count": len(outputs), "overall": overall, "checkpoints": outputs,
            "note": "Checkpoint judgments are correlated; these are not independent conversations."}
