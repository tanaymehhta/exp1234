"""
Shor's Algorithm using Qiskit
Factors a number N into its prime factors using quantum computing.
"""

from qiskit import QuantumCircuit
from qiskit.circuit.library import QFT
from qiskit_aer import AerSimulator
from qiskit.primitives import Sampler
import numpy as np
from math import gcd
from fractions import Fraction


def c_amod15(a, power):
    """Controlled multiplication by a mod 15."""
    U = QuantumCircuit(4)
    for _ in range(power):
        if a in [2, 13]:
            U.swap(2, 3)
            U.swap(1, 2)
            U.swap(0, 1)
        if a in [7, 8]:
            U.swap(0, 1)
            U.swap(1, 2)
            U.swap(2, 3)
        if a in [4, 11]:
            U.swap(1, 3)
            U.swap(0, 2)
        if a in [7, 11, 13]:
            for q in range(4):
                U.x(q)
    U = U.to_gate()
    U.name = f"{a}^{power} mod 15"
    c_U = U.control()
    return c_U


def qpe_amod15(a):
    """Quantum Phase Estimation for finding the period of a mod 15."""
    n_count = 8  # number of counting qubits
    qc = QuantumCircuit(n_count + 4, n_count)

    # Initialize counting qubits in superposition
    for q in range(n_count):
        qc.h(q)

    # Initialize the auxiliary register in state |1>
    qc.x(n_count)

    # Apply controlled-U operations
    for q in range(n_count):
        qc.append(c_amod15(a, 2**q), [q] + [i + n_count for i in range(4)])

    # Apply inverse QFT
    qc.append(QFT(n_count, inverse=True), range(n_count))

    # Measure
    qc.measure(range(n_count), range(n_count))

    return qc


def run_shors_algorithm(N=15):
    """
    Run Shor's algorithm to factor N.
    For simplicity, this example factors 15.
    """
    print(f"Factoring N = {N}")
    print("=" * 40)

    # Choose a random 'a' coprime to N
    a = 7  # Using 7 for this example (coprime to 15)
    print(f"Using a = {a}")

    # Build and run the quantum circuit
    qc = qpe_amod15(a)
    print(f"Circuit created with {qc.num_qubits} qubits")

    # Simulate
    simulator = AerSimulator()
    from qiskit import transpile
    transpiled = transpile(qc, simulator)
    job = simulator.run(transpiled, shots=1024)
    result = job.result()
    counts = result.get_counts()

    print("\nMeasurement results:")
    # Get the most frequent results
    sorted_counts = sorted(counts.items(), key=lambda x: x[1], reverse=True)

    factors_found = set()

    for measured, count in sorted_counts[:5]:
        # Convert binary to decimal
        decimal = int(measured, 2)
        # Calculate phase
        phase = decimal / (2**8)
        print(f"  {measured} (decimal: {decimal}) -> phase: {phase:.4f}, count: {count}")

        # Use continued fractions to find the period
        frac = Fraction(phase).limit_denominator(N)
        r = frac.denominator

        if r % 2 == 0:
            guess1 = gcd(a**(r//2) - 1, N)
            guess2 = gcd(a**(r//2) + 1, N)

            if guess1 not in [1, N]:
                factors_found.add(guess1)
            if guess2 not in [1, N]:
                factors_found.add(guess2)

    print("\n" + "=" * 40)
    if factors_found:
        factors = sorted(factors_found)
        print(f"Factors found: {factors}")
        print(f"Verification: {factors[0]} x {N // factors[0]} = {N}")
    else:
        print("No non-trivial factors found in this run. Try again!")

    return factors_found


if __name__ == "__main__":
    print("Shor's Algorithm - Quantum Factoring")
    print("Using Qiskit to factor 15\n")
    run_shors_algorithm(15)
