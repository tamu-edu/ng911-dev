import argparse
import copy
import difflib
import ipaddress
import pathlib
import sys

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
ALL_TESTS_ROOT = REPO_ROOT / "templates" / "ALL_TESTS"

TEST_SUITE_HOST_IP = "10.140.140.253"
FE_POOL_START, FE_POOL_MAX, FE_POOL_MASK = (
    "192.168.49.107",
    "192.168.49.254",
    "255.255.255.0",
)
OTHER_POOL_START, OTHER_POOL_MAX, OTHER_POOL_MASK = (
    "10.140.140.130",
    "10.140.140.254",
    "255.255.255.128",
)


class PoolExhausted(RuntimeError):
    pass


class IpPool:
    """Hands out the next free IP from a fixed pool."""

    def __init__(self, start: str, max_ip: str):
        self._next = ipaddress.IPv4Address(start)
        self._max = ipaddress.IPv4Address(max_ip)

    def take(self) -> str:
        if self._next > self._max:
            raise PoolExhausted(f"no free addresses left below {self._max}")
        ip = str(self._next)
        self._next += 1
        return ip


def find_all_tests_target(master_path: pathlib.Path) -> pathlib.Path | None:
    """Find the ALL_TESTS copy matching this master template's filename, if any."""
    matches = list(ALL_TESTS_ROOT.glob(f"*/{master_path.name}"))
    if not matches:
        return None
    if len(matches) > 1:
        raise RuntimeError(
            f"Multiple ALL_TESTS copies for {master_path.name}: {matches}"
        )
    return matches[0]


def find_fe_id(lab_config: dict) -> str:
    """Return the id of the entity being tested (role IUT)."""
    for entity in lab_config.get("entities", []):
        if "IUT" in (entity.get("role") or []):
            return entity.get("function") or entity.get("name")
    raise ValueError("No entity with role 'IUT' found")


def load_existing_entity_ip_map(
    all_tests_path: pathlib.Path,
) -> dict[str, tuple[str, str]]:
    """Read already-committed ip/mask per entity from the ALL_TESTS file, so they don't get reshuffled."""
    if not all_tests_path.exists():
        return {}
    with all_tests_path.open() as f:
        existing = (yaml.safe_load(f) or {}).get("lab_config", {})
    ip_map: dict[str, tuple[str, str]] = {}
    for entity in existing.get("entities", []):
        for iface in entity.get("interfaces", []):
            if iface.get("ip"):
                ip_map[entity["name"]] = (iface["ip"], iface.get("mask", ""))
                break
    return ip_map


def regenerate(master_path: pathlib.Path):
    """Build the ALL_TESTS version of one master template: full copy + one ip/mask per entity."""
    with master_path.open() as f:
        master = yaml.safe_load(f)["lab_config"]

    all_tests_path = find_all_tests_target(master_path)
    if all_tests_path is None:
        return None, None

    existing_ips = load_existing_entity_ip_map(all_tests_path)
    fe_pool = IpPool(FE_POOL_START, FE_POOL_MAX)
    other_pool = IpPool(OTHER_POOL_START, OTHER_POOL_MAX)

    config = copy.deepcopy(master)
    config["test_suite_host_ip"] = TEST_SUITE_HOST_IP

    for entity in config.get("entities", []):
        name = entity["name"]
        is_iut = "IUT" in (entity.get("role") or [])

        if name in existing_ips:
            ip, mask = existing_ips[name]
        else:
            try:
                ip, mask = (
                    (fe_pool.take(), FE_POOL_MASK)
                    if is_iut
                    else (other_pool.take(), OTHER_POOL_MASK)
                )
            except PoolExhausted as e:
                raise RuntimeError(f"{name}: {e}")

        for iface in entity.get("interfaces", []):
            iface["ip"], iface["mask"] = ip, mask

    rendered = yaml.safe_dump(
        {"lab_config": config}, sort_keys=False, default_flow_style=False
    )
    return all_tests_path, rendered


def main() -> int:
    """CLI entrypoint: regenerate, or with --check only diff and fail if out of sync."""
    parser = argparse.ArgumentParser()
    parser.add_argument("master_templates", nargs="+", type=pathlib.Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    out_of_sync = False

    for master_path in args.master_templates:
        try:
            target_path, rendered = regenerate(master_path)
        except (RuntimeError, ValueError) as e:
            print(f"::error::{master_path}: {e}", file=sys.stderr)
            out_of_sync = True
            continue

        if target_path is None:
            print(f"· {master_path}: no ALL_TESTS copy, skipping")
            continue

        current = target_path.read_text() if target_path.exists() else ""

        if args.check:
            if current != rendered:
                out_of_sync = True
                print(f"\n❌ {target_path} out of sync with {master_path}")
                sys.stdout.writelines(
                    difflib.unified_diff(
                        current.splitlines(keepends=True),
                        rendered.splitlines(keepends=True),
                        fromfile=str(target_path),
                        tofile=f"{target_path} (regenerated)",
                    )
                )
            else:
                print(f"✅ {target_path} in sync")
        else:
            target_path.write_text(rendered)
            print(f"✔ Regenerated {target_path}")

    if args.check and out_of_sync:
        print("\nRun locally without --check and commit the result.", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
