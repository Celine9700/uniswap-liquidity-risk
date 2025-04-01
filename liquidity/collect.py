"""Download pool events, pool state and gas prices from a public Ethereum endpoint.

Usage: python collect.py main dev | main holdout | transfer holdout
Finished days are cached, so an interrupted run continues where it stopped.
"""
from concurrent.futures import ThreadPoolExecutor
