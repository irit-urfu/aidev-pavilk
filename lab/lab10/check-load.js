import http from "k6/http";
import {check, sleep} from "k6";
import exec from "k6/execution";
import {SharedArray} from "k6/data";

const data = new SharedArray("isolated fixtures", () => [JSON.parse(open(__ENV.LAB10_LOAD_DATA))])[0];
const origin = __ENV.LAB10_ORIGIN;
if (!/^http:\/\/127\.0\.0\.1:[0-9]{1,5}$/.test(origin || "")) throw new Error("Use an isolated loopback server");
const base = origin + "/api/v1/trips/";
const phase = () => Date.now() - exec.scenario.startTime < 60000 ? "warmup" : "measure";
const thresholds = {};
for (const [op, ms] of [["page", 2000], ["place", 1000], ["vote", 1000], ["fixation", 1000]]) {
    thresholds[`http_req_duration{operation:${op},phase:measure}`] = [`p(95)<=${ms}`];
    thresholds[`http_req_failed{operation:${op},phase:measure}`] = ["rate<=0.05"];
    thresholds[`checks{operation:${op},phase:measure}`] = ["rate>=0.95"];
}
export const options = {
    scenarios: {
        participants: {
            executor: "ramping-vus", startVUs: 0, exec: "participant",
            stages: [{duration: "1m", target: 100}, {duration: "5m", target: 100}],
            gracefulRampDown: "0s", gracefulStop: "5s",
        },
        organizer: {executor: "constant-vus", vus: 1, duration: "6m", exec: "organizer", gracefulStop: "5s"},
    },
    thresholds,
    summaryTrendStats: ["avg", "p(95)", "p(99)", "max"],
};

function send(method, url, data, member, operation, status, bodyCheck = () => true) {
    const tags = {operation, phase: phase()};
    const response = http.request(method, url, data === null ? null : JSON.stringify(data), {
        headers: {
            "Content-Type": "application/json", "X-CSRFToken": member.csrf,
            Cookie: `sessionid=${member.session}; csrftoken=${member.csrf}`,
        },
        tags,
        timeout: "7s",
    });
    check(response, {"status and expected response": (r) => {
        if (r.status !== status) return false;
        try { return bodyCheck(r); } catch { return false; }
    }}, tags);
    return response;
}

let previous = null;
export function participant() {
    const member = data.vu[exec.vu.idInTest - 1]; if (!member) exec.test.abort("Missing fixture for virtual user " + exec.vu.idInTest);
    send("GET", origin + "/trips/" + data.main, null, member, "shell", 200);
    send("GET", base + data.main + "/places", null, member, "page", 200,
        (r) => r.json("places").length === 100 && r.json("cost.participant_count") === 30);
    if (exec.scenario.iterationInInstance % 2 === 0) {
        const location = base + member.trip + "/places";
        if (previous) {
            const removed = send("DELETE", location + "/" + previous, null, member, "remove", 200);
            if (removed.status === 200) previous = null;
        }
        if (!previous) {
            const created = send("POST", location, {title: "Добавленное место", price: 500}, member, "place", 201,
                (r) => r.json("cost.per_group") === 500);
            if (created.status === 201) previous = created.json("place.id");
        }
    } else {
        send("PUT", base + data.main + "/polls/" + data.poll + "/places/" + data.votePlace + "/my-vote",
            {choice: "for"}, member, "vote", 200,
            (r) => r.json("choice") === "for" && r.json("cost.per_group") === 1500000);
    }
    sleep(3);
}

let fixed = false;
export function organizer() {
    const member = data.fix;
    const response = send(fixed ? "DELETE" : "PUT", base + member.trip + "/fixation",
        fixed ? null : {place_ids: [member.place]}, member, "fixation", 200,
        (r) => r.json("is_fixed") === !fixed && r.json("cost.per_group") === 500);
    if (response.status === 200) fixed = !fixed;
    sleep(3);
}
