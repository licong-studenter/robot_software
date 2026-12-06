import time

from robotstudio_gateway.sim import SimManager


def test_pendulum_state_and_rendered_frame() -> None:
    sim = SimManager()
    try:
        state = sim.load("pendulum")
        assert state["loaded"] is True
        assert state["actuators"][0]["name"] == "hinge_motor"
        assert state["jointInfo"][0]["name"] == "hinge"

        deadline = time.time() + 8
        frame = sim.frame()
        while time.time() < deadline and not frame["image"]:
            time.sleep(0.2)
            frame = sim.frame()

        assert frame["image"].startswith("data:image/jpeg;base64,")
        assert frame["width"] == 640
        assert frame["height"] == 480
    finally:
        sim.stop()
