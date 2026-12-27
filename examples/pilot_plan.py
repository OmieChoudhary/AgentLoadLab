"""Validate and count draft work without collecting data or predicting."""

import argparse
import json
from pathlib import Path

from agentloadlab.config import ConfigurationError, config_hash
from agentloadlab.pilot import (
    SEED_ROLES,
    Design,
    Protocol,
    plan,
    require_frozen,
    schedule,
    verify_topologies,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--protocol", type=Path, default=Path("research/pilot_protocol.json")
    )
    parser.add_argument("--configs", type=Path, default=Path("configs"))
    parser.add_argument(
        "--schedule", action="store_true", help="include ordered fixture slots"
    )
    parser.add_argument(
        "--require-frozen", action="store_true", help="verify draft refusal"
    )
    args = parser.parse_args()
    try:
        protocol = Protocol.model_validate_json(args.protocol.read_bytes())
        verify_topologies(protocol, args.configs)
        if args.require_frozen:
            require_frozen(protocol, None, args.configs)
        designs = {
            "A": Design(
                calibration_batches=3,
                reference_repetitions=3,
                operating_points=(2, 4, 6, 8, 10),
            ),
            "B": Design(
                calibration_batches=3,
                reference_repetitions=5,
                operating_points=(2, 3, 4, 6, 8, 10),
            ),
            "C": Design(
                calibration_batches=3,
                reference_repetitions=5,
                operating_points=tuple(range(2, 11)),
            ),
        }
        result = {
            "status": protocol.status,
            "protocol_digest": config_hash(protocol),
            "selected": plan(protocol).model_dump(mode="json"),
            "budget": protocol.budget.model_dump(mode="json"),
            "alternatives": {
                ident: plan(protocol, design).model_dump(mode="json")
                for ident, design in designs.items()
            },
            "seed_namespaces": SEED_ROLES,
            "schedule": [r.model_dump(mode="json") for r in schedule(protocol)]
            if args.schedule
            else None,
        }
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError, ConfigurationError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    main()
