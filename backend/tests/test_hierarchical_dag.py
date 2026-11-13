import pytest
from app.agents.supervisor import detect_heuristic_archetype, build_task_streams_from_subagents


def test_attendance_payroll_chat_admin_multi_depth_decomposition():
    prompt = (
        "add a attendence button which sends me to a screen asking me to take my picture , "
        "and it will mark attendence only when i am wichtin my given geofencing radius upto 1km "
        "and there must be a pay roll button as well which will be updated by hr "
        "and there must be a chat system as well where ppl can communicate with anyone in the office "
        "apart from this i want you to add a feature only available to admin@gmail.com so it can remove and add people"
    )
    archetype, is_multi, req_test, req_rev, summary, subagents = detect_heuristic_archetype(prompt)

    assert is_multi is True
    assert archetype == "feature_engineering"
    assert len(subagents) == 9

    # Build hierarchical task streams
    streams = build_task_streams_from_subagents(subagents)
    assert len(streams) == 4

    stream_ids = [s["stream_id"] for s in streams]
    assert "stream_attendance" in stream_ids
    assert "stream_payroll" in stream_ids
    assert "stream_chat" in stream_ids
    assert "stream_admin" in stream_ids

    # Verify stream depths
    attendance_stream = next(s for s in streams if s["stream_id"] == "stream_attendance")
    assert len(attendance_stream["nodes"]) == 3
    assert [n["depth"] for n in attendance_stream["nodes"]] == [1, 2, 3]
    assert attendance_stream["nodes"][0]["role"] == "data_specialist"
    assert attendance_stream["nodes"][1]["role"] == "frontend_specialist"
    assert attendance_stream["nodes"][2]["role"] == "component_specialist"

    payroll_stream = next(s for s in streams if s["stream_id"] == "stream_payroll")
    assert len(payroll_stream["nodes"]) == 2
    assert [n["depth"] for n in payroll_stream["nodes"]] == [1, 2]

    chat_stream = next(s for s in streams if s["stream_id"] == "stream_chat")
    assert len(chat_stream["nodes"]) == 2
    assert [n["depth"] for n in chat_stream["nodes"]] == [1, 2]

    admin_stream = next(s for s in streams if s["stream_id"] == "stream_admin")
    assert len(admin_stream["nodes"]) == 2
    assert [n["depth"] for n in admin_stream["nodes"]] == [1, 2]


def test_wipe_animals_react_multi_depth_decomposition():
    prompt = (
        "delete all files make a text file which gets information about lion tiger and owl "
        "aso createa a react project which have dashboard and nav bar having multiple school information"
    )
    archetype, is_multi, req_test, req_rev, summary, subagents = detect_heuristic_archetype(prompt)

    assert is_multi is True
    assert archetype == "feature_engineering"

    streams = build_task_streams_from_subagents(subagents)
    assert len(streams) == 3

    stream_ids = [s["stream_id"] for s in streams]
    assert "stream_workspace" in stream_ids
    assert "stream_animals" in stream_ids
    assert "stream_react_school" in stream_ids

    workspace_stream = next(s for s in streams if s["stream_id"] == "stream_workspace")
    assert len(workspace_stream["nodes"]) == 1
    assert workspace_stream["nodes"][0]["depth"] == 1

    animals_stream = next(s for s in streams if s["stream_id"] == "stream_animals")
    assert len(animals_stream["nodes"]) == 2
    assert [n["depth"] for n in animals_stream["nodes"]] == [1, 2]

    react_stream = next(s for s in streams if s["stream_id"] == "stream_react_school")
    assert len(react_stream["nodes"]) == 2
    assert [n["depth"] for n in react_stream["nodes"]] == [1, 2]

