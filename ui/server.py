from flask import Flask, render_template_string
from flask_socketio import SocketIO

app = Flask(__name__)
socketio = SocketIO(app)

STATE = {
    "status": "idle",
    "last_input": None,
    "last_response": None,
    "memory": [],
    "actions": []
}

HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Morgana OS</title>
    <style>
        body { background:#0d0d0d; color:white; font-family:Arial; }
        .box { padding:20px; border:1px solid #333; margin:10px; }
    </style>
</head>
<body>

<h1>MORGANA OS</h1>

<div class="box">
<h3>Status</h3>
<p id="status"></p>
</div>

<div class="box">
<h3>Last Input</h3>
<p id="input"></p>
</div>

<div class="box">
<h3>Last Response</h3>
<p id="response"></p>
</div>

<div class="box">
<h3>Memory</h3>
<ul id="memory"></ul>
</div>

<script src="https://cdn.socket.io/4.5.0/socket.io.min.js"></script>
<script>
var socket = io();

socket.on('update', function(data){

    document.getElementById("status").innerText = data.status;
    document.getElementById("input").innerText = data.last_input;
    document.getElementById("response").innerText = data.last_response;

    let mem = document.getElementById("memory");
    mem.innerHTML = "";
    data.memory.slice(-10).forEach(m=>{
        let li = document.createElement("li");
        li.innerText = m;
        mem.appendChild(li);
    });

});
</script>

</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML)


def update_state(new_state):
    STATE.update(new_state)
    socketio.emit("update", STATE)


def run_ui():
    socketio.run(app, host="0.0.0.0", port=5000)