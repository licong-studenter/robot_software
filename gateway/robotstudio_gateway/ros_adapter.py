"""rclpy adapter for graph inspection, topic I/O, services and actions."""

from __future__ import annotations

import asyncio
import json
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

from .ros_env import activate_ros_environment, build_ros_env


class RosAdapter:
    def __init__(self, emit: Callable[[str, Any], None] | None = None) -> None:
        self._emit = emit or (lambda _kind, _data: None)
        self._lock = threading.RLock()
        self._subscriptions: dict[str, Any] = {}
        self._publishers: dict[str, Any] = {}
        self._started = False
        self._node: Any = None
        self._executor: Any = None
        self._thread: threading.Thread | None = None
        self._rclpy: Any = None

    @property
    def started(self) -> bool:
        return self._started

    def start(self) -> None:
        if self._started:
            return
        activate_ros_environment()
        import rclpy
        from rclpy.executors import SingleThreadedExecutor

        rclpy.init(args=None)
        self._rclpy = rclpy
        self._node = rclpy.create_node("robotstudio_gateway")
        self._executor = SingleThreadedExecutor()
        self._executor.add_node(self._node)
        self._thread = threading.Thread(target=self._spin, name="robotstudio-rclpy", daemon=True)
        self._thread.start()
        self._started = True

    def _spin(self) -> None:
        try:
            self._executor.spin()
        except Exception as exc:  # shutdown races are expected
            self._emit("gateway.log", {"level": "error", "message": f"ROS executor stopped: {exc}"})

    def stop(self) -> None:
        if not self._started:
            return
        with self._lock:
            for sub in self._subscriptions.values():
                try:
                    self._node.destroy_subscription(sub)
                except Exception:
                    pass
            for pub in self._publishers.values():
                try:
                    self._node.destroy_publisher(pub)
                except Exception:
                    pass
            self._subscriptions.clear()
            self._publishers.clear()
            try:
                self._executor.shutdown()
            except Exception:
                pass
            try:
                self._node.destroy_node()
            except Exception:
                pass
            try:
                self._rclpy.shutdown()
            except Exception:
                pass
            self._started = False

    def _require_started(self) -> None:
        if not self._started:
            raise RuntimeError("ROS adapter is not started")

    @staticmethod
    def _type_to_str(type_obj: Any) -> str:
        return f"{type_obj.__module__.replace('._', '/').replace('.', '/')}/{type_obj.__name__}"

    def snapshot(self) -> dict[str, Any]:
        self._require_started()
        with self._lock:
            nodes = sorted(self._node.get_node_names())
            topics = [
                {"name": name, "types": list(types)}
                for name, types in sorted(self._node.get_topic_names_and_types())
            ]
            services = [
                {"name": name, "types": list(types)}
                for name, types in sorted(self._node.get_service_names_and_types())
            ]
            try:
                actions = [
                    {"name": name, "types": list(types)}
                    for name, types in sorted(self._node.get_action_names_and_types())
                ]
            except AttributeError:
                actions = []
        return {
            "nodes": [{"name": n} for n in nodes],
            "topics": topics,
            "services": services,
            "actions": actions,
            "timestamp": time.time(),
        }

    def interface_show(self, ros_type: str) -> str:
        env = build_ros_env()
        proc = subprocess.run(
            ["ros2", "interface", "show", ros_type],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=20,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or f"Cannot show interface {ros_type}")
        return proc.stdout

    def _message_type(self, type_name: str) -> Any:
        from rosidl_runtime_py.utilities import get_message

        return get_message(type_name)

    def _fill_message(self, msg: Any, values: dict[str, Any]) -> Any:
        from rosidl_runtime_py.set_message import set_message_fields

        set_message_fields(msg, values)
        return msg

    def _to_dict(self, msg: Any) -> dict[str, Any]:
        from rosidl_runtime_py.convert import message_to_ordereddict

        return message_to_ordereddict(msg)

    async def _await_future(self, future: Any, timeout: float) -> Any:
        loop = asyncio.get_running_loop()
        completed = loop.create_future()

        def done_callback(done: Any) -> None:
            if not completed.done():
                loop.call_soon_threadsafe(completed.set_result, done)

        future.add_done_callback(done_callback)
        try:
            done = await asyncio.wait_for(completed, timeout=timeout)
        except TimeoutError:
            future.cancel()
            raise
        return done.result()

    def publish(self, topic: str, type_name: str, message: dict[str, Any]) -> dict[str, Any]:
        self._require_started()
        with self._lock:
            key = f"{topic}|{type_name}"
            pub = self._publishers.get(key)
            if pub is None:
                msg_type = self._message_type(type_name)
                pub = self._node.create_publisher(msg_type, topic, 10)
                self._publishers[key] = pub
            msg = self._fill_message(self._message_type(type_name)(), message)
            pub.publish(msg)
        return {"topic": topic, "type": type_name, "published": True}

    async def echo(self, topic: str, type_name: str, duration: float = 2.0, limit: int = 20) -> list[Any]:
        self._require_started()
        loop = asyncio.get_running_loop()
        samples: list[Any] = []
        done = loop.create_future()
        msg_type = self._message_type(type_name)

        def callback(msg: Any) -> None:
            if len(samples) < limit:
                samples.append(self._to_dict(msg))
            if len(samples) >= limit and not done.done():
                loop.call_soon_threadsafe(done.set_result, None)

        with self._lock:
            sub = self._node.create_subscription(msg_type, topic, callback, 10)
        try:
            await asyncio.wait_for(done, timeout=max(0.1, min(duration, 30.0)))
        except TimeoutError:
            pass
        finally:
            with self._lock:
                try:
                    self._node.destroy_subscription(sub)
                except Exception:
                    pass
        return samples

    def subscribe(self, subscription_id: str, topic: str, type_name: str) -> dict[str, Any]:
        self._require_started()
        msg_type = self._message_type(type_name)

        def callback(msg: Any) -> None:
            self._emit("topic.sample", {
                "subscriptionId": subscription_id,
                "topic": topic,
                "type": type_name,
                "message": self._to_dict(msg),
                "timestamp": time.time(),
            })

        with self._lock:
            old = self._subscriptions.pop(subscription_id, None)
            if old is not None:
                self._node.destroy_subscription(old)
            sub = self._node.create_subscription(msg_type, topic, callback, 10)
            self._subscriptions[subscription_id] = sub
        return {"subscriptionId": subscription_id}

    def unsubscribe(self, subscription_id: str) -> dict[str, Any]:
        self._require_started()
        with self._lock:
            sub = self._subscriptions.pop(subscription_id, None)
            if sub is not None:
                self._node.destroy_subscription(sub)
        return {"subscriptionId": subscription_id, "removed": sub is not None}

    async def call_service(self, service: str, type_name: str, request: dict[str, Any], timeout: float = 10.0) -> dict[str, Any]:
        self._require_started()
        from rosidl_runtime_py.utilities import get_service

        srv_type = get_service(type_name)
        client = self._node.create_client(srv_type, service)
        try:
            if not await asyncio.to_thread(client.wait_for_service, timeout):
                raise RuntimeError(f"Service unavailable: {service}")
            req = self._fill_message(srv_type.Request(), request)
            future = client.call_async(req)
            response = await self._await_future(future, timeout + 1)
            if response is None:
                raise RuntimeError(f"Service call failed: {service}")
            return {"service": service, "response": self._to_dict(response)}
        finally:
            with self._lock:
                self._node.destroy_client(client)

    async def send_action(self, action: str, type_name: str, goal: dict[str, Any], timeout: float = 30.0) -> dict[str, Any]:
        self._require_started()
        from rclpy.action import ActionClient
        from rosidl_runtime_py.utilities import get_action

        action_type = get_action(type_name)
        client = ActionClient(self._node, action_type, action)
        try:
            if not await asyncio.to_thread(client.wait_for_server, timeout):
                raise RuntimeError(f"Action server unavailable: {action}")
            goal_msg = self._fill_message(action_type.Goal(), goal)
            send_future = client.send_goal_async(goal_msg)
            goal_handle = await self._await_future(send_future, timeout + 1)
            if not goal_handle.accepted:
                return {"action": action, "accepted": False}
            result_future = goal_handle.get_result_async()
            result = await self._await_future(result_future, timeout + 1)
            return {
                "action": action,
                "accepted": True,
                "status": int(result.status),
                "result": self._to_dict(result.result),
            }
        finally:
            with self._lock:
                self._node.destroy_client(client)

    def emergency_stop(self) -> dict[str, Any]:
        results = []
        for topic in ("/cmd_vel", "/cmd_vel_nav", "/cmd_vel_smoothed"):
            try:
                self.publish(topic, "geometry_msgs/msg/Twist", {"linear": {"x": 0.0}, "angular": {"z": 0.0}})
                results.append({"topic": topic, "ok": True})
            except Exception as exc:
                results.append({"topic": topic, "ok": False, "error": str(exc)})
        return {"stopped": True, "topics": results, "timestamp": time.time()}

    def new_subscription_id(self) -> str:
        return uuid.uuid4().hex[:12]

    def remaining_methods(self) -> list[str]:
        return list(self._publishers) + list(self._subscriptions)
