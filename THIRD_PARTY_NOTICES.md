# Third-party notices

## Material in this checkout

The screenshots show source and results from Pallets’ [ItsDangerous](https://github.com/pallets/itsdangerous) at commit `672971d66a2ef9f85151e53283113f33d642dabd`. Copyright 2011 Pallets. Keep the [full BSD notice, conditions and disclaimer](docs/screenshots/ITSDANGEROUS-LICENSE.txt) with redistributed excerpts. The evaluation records also identify upstream files and symbols. Importing a repository does not grant rights to redistribute its contents.

## Components fetched separately

The source release contains dependency specifications and download instructions. Upstream terms continue to apply to each component. Review the actual artifacts before distributing a compiled client, wheel collection, container, model cache or offline installer.

- [Web](web/package-lock.json) and [MCP](mcp/package-lock.json) dependencies include MIT, ISC and BSD packages. Retain applicable copyright, permission and disclaimer text in distributed bundles. Include the Inter copyright and [OFL 1.1](https://openfontlicense.org/open-font-license-official-text/) text when shipping the font. Respect any reserved names for modified fonts. If shipping caniuse-lite data, provide [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) attribution, license link and change information.
- [Backend](backend/uv.lock) and [inference](backend/inference/uv.lock) include permissively licensed packages and components with additional conditions. When distributing [MPL 2.0](https://www.mozilla.org/en-US/MPL/2.0/) files such as pathspec or certifi in executable form, make the covered source, including modifications, available and tell recipients how to obtain it. For psycopg and psycopg-binary, follow [LGPL v3](https://www.gnu.org/licenses/lgpl-3.0.html) notice, license, source and library replacement or relinking requirements. Check bundled native libraries separately.
- [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and [Qwen2.5-Coder 0.5B Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF) declare [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). For Apache components, include the license, preserve applicable attribution and NOTICE material and mark modified files. Model weights are downloaded separately.
- [Compose](compose.yaml) references PostgreSQL with pgvector, Redis and llama.cpp images. [Redis 8](https://redis.io/legal/licenses/) offers AGPLv3, RSALv2 or SSPLv1. Evaluate the chosen terms for redistribution, modification and network use. The Python Redis client has a separate license. Check base image and operating system packages before shipping images.
