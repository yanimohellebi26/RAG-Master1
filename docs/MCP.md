# Serveur MCP

`mcp_server.py` expose la recherche de cours à un client MCP (Claude Desktop, Claude Code, ou tout
autre client du protocole). Il est écrit avec le [SDK Python officiel](https://github.com/modelcontextprotocol/python-sdk)
et communique par stdio. Il ne fait que lire.

| Outil | Paramètres | Résultat |
|---|---|---|
| `list_subjects` | aucun | matières présentes dans le dossier de cours |
| `search_courses` | `question`, `subject` (facultatif), `max_results` (1 à 20, 5 par défaut) | passages avec matière, type, fichier et texte |

La recherche est BM25 si aucun index n'existe ou si aucune clé n'est configurée. Sinon, c'est la
recherche hybride de l'application. Le champ `method` du résultat dit laquelle a servi.

## Essayer

```bash
pip install -r requirements.txt
RAG_COURSES_DIR=examples/corpus python mcp_server.py
```

Le serveur attend alors un client. Exemple de configuration :

```json
{
  "mcpServers": {
    "rag-master1": {
      "command": "python",
      "args": ["/chemin/vers/RAG-Master1/mcp_server.py"],
      "env": { "RAG_COURSES_DIR": "examples/corpus" }
    }
  }
}
```

`tests/test_mcp_server.py` lance le serveur dans un processus séparé et l'appelle avec le client
du SDK.

## Connecteurs

YouTube, Notion, Google Drive et Gmail (`connectors/`) sont des classes Python appelées par l'API
Flask. Elles ne passent pas par le protocole MCP. `GET /api/connectors` donne leur état.
