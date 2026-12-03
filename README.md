# Tossi ANAF Registry

The A2A-T agent registry: every TOSSI agent registers here with its skills, and the agents and the orchestration find each other through it. Part of Tossi ANAF, the agent framework of TOSSI.

It runs as a container on the TOSSI platform: `./tossi install` in
[TOSSI-DEPLOY](https://github.com/TOSSI-Foundation/TOSSI-DEPLOY) deploys it with the NMS and the agents.

## Build

```bash
docker build -t tossi-anaf-registry:<version> .
```

## Tests

```bash
pip install -r requirements.txt
python -m pytest tests
```

## Licence

Apache-2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE).
