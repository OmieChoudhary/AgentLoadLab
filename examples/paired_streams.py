"""Use identical service-latency draws in two pilot configurations."""

from agentloadlab.randomness import random_stream

if __name__ == "__main__":
    for topology in ("inference", "erp"):
        latency = random_stream(41, "latency", "invoice-1", "erp", "attempt-1")
        print(topology, latency.random())
