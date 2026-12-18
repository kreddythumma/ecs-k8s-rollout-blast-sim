"""Module entrypoint enabling `python3 -m ecs_k8s_rollout_blast_sim`."""

from ecs_k8s_rollout_blast_sim.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
