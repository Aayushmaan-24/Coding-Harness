TOOLS = [
    {
        "type" : "function",
        "function" : {
            "name" : "run_command",
            "description" : "run a shell command in the sandbox workspace and return its output.",
            "parameters" : {
                "type" : "object", 
                "properties" : {
                    "command": {"type": "string", "description": "Shell command to run"},
                    "timeout": {"type": "integer", "description": "Seconds before kill (default 60)"},
                },
                "required" : ["command"],
            },
        },
    },

    {
        "type" : "function",
        "function" : {
            "name" : "read_file",
            "description" : "read a text file from the workspace",
            "parameters" : {
                "type" : "object",
                "properties" : {"path" : {"type" : "string"}},
                "required" : ["path"],
            },
        },
    },

    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files in a workspace directory.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Default '.'"}},
                "required": [],
            },
        },
    },
]