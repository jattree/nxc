use crate::core;
use serde_json::{Value, json};
use std::io::{self, BufRead, Write};

fn schema(op: &str) -> Value {
    let mut props = json!({"recipe":{"type":"string"},"patch":{"type":"string"},
                           "originals":{"type":"array","items":{"type":"string"}}});
    let fields: &[&str] = match op {
        "scan" => &["folder"],
        "thumbnail" => &["asset"],
        "export" | "preview-import" => &["asset", "file"],
        "build" => &["output", "edits"],
        _ => &[],
    };
    let mut required = vec!["recipe"];
    for &key in fields {
        props[key] = if key == "edits" {
            json!({"type":"object","additionalProperties":{"type":"string"}})
        } else {
            json!({"type":"string"})
        };
        required.push(key);
    }
    if matches!(op, "thumbnail" | "export" | "preview-import" | "build") {
        required.push("originals");
    }
    json!({"type":"object","properties":props,"required":required,"additionalProperties":false})
}

fn respond(q: Value) -> Option<Value> {
    let id = q.get("id").cloned();
    let error = |code, message: &str| json!({"jsonrpc":"2.0","id":id,"error":{"code":code,"message":message}});
    if q["jsonrpc"] != "2.0" || !q["method"].is_string() {
        return Some(error(-32600, "Invalid request"));
    }
    id.as_ref()?;
    let result = match q["method"].as_str()? {
        "initialize" => {
            let protocol = q["params"]["protocolVersion"].as_str().unwrap_or("");
            let version = match protocol {
                "2024-11-05" | "2025-03-26" | "2025-06-18" => protocol,
                _ => "2025-11-25",
            };
            json!({"protocolVersion":version,"serverInfo":{"name":"nxc-workbench","version":env!("CARGO_PKG_VERSION")},"capabilities":{"tools":{}}})
        }
        "ping" => json!({}),
        "tools/list" => json!({"tools":core::OPS.iter().map(|(op,desc)|json!({
            "name":op.replace('-',"_"),"description":desc,"inputSchema":schema(op)
        })).collect::<Vec<_>>()}),
        "tools/call" => {
            let op = q["params"]["name"].as_str().unwrap_or("").replace('_', "-");
            if !core::OPS.iter().any(|o| o.0 == op) {
                return Some(error(-32602, "Unknown tool"));
            }
            match core::call(&op, q["params"]["arguments"].clone()) {
                Ok(v) => {
                    json!({"content":[{"type":"text","text":v.to_string()}],"structuredContent":v})
                }
                Err(e) => json!({"isError":true,"content":[{"type":"text","text":e}]}),
            }
        }
        _ => return Some(error(-32601, "Method not found")),
    };
    Some(json!({"jsonrpc":"2.0","id":id,"result":result}))
}

pub fn serve() -> Result<(), String> {
    let mut out = io::stdout().lock();
    for line in io::stdin().lock().lines() {
        let reply = match serde_json::from_str(&line.map_err(|e| e.to_string())?) {
            Ok(q) => respond(q),
            Err(_) => Some(
                json!({"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}),
            ),
        };
        if let Some(r) = reply {
            writeln!(out, "{r}")
                .and_then(|_| out.flush())
                .map_err(|e| e.to_string())?;
        }
    }
    Ok(())
}
