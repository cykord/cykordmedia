bash 9<&0 <<'CYKORD_OPERATOR'
set +x
set -euo pipefail
umask 077
[[ -t 9 && -t 1 && $KC_DB_SCHEMA == keycloak &&
   ${KC_HOSTNAME%/} == https://cykord-staging-auth-phfya.ondigitalocean.app ]] ||
   { echo 'Use the interactive staging Keycloak console only.'; exit 1; }
work=$(mktemp -d)
trap 'rm -f "$work/Operator.java"; rmdir "$work"' EXIT
cat >"$work/Operator.java" <<'JAVA'
import com.fasterxml.jackson.databind.*;
import java.net.*;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import static java.nio.charset.StandardCharsets.UTF_8;

class Operator {
    static final String local = "http://127.0.0.1:8080";
    static final String origin = "https://cykord-staging-auth-phfya.ondigitalocean.app";
    static final String realm = "cykord-staging", name = "staging-operator", boot = "cykord-bootstrap";
    static final String root = "/admin/realms/" + realm;
    static final ObjectMapper json = new ObjectMapper();
    static final HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(8)).build();
    static String stage = "console check", token;

    static void check(boolean ok) {
        if (!ok) throw new IllegalStateException();
    }
    static String secret(String prompt) {
        char[] s = System.console().readPassword("%s (hidden): ", prompt);
        check(s != null && s.length > 0);
        try { return URLEncoder.encode(new String(s), UTF_8); }
        finally { Arrays.fill(s, '\0'); }
    }
    static JsonNode request(String method, String path, String body, int expected) throws Exception {
        boolean login = path.startsWith("https://") || path.startsWith("http://");
        var b = HttpRequest.newBuilder(URI.create(login ? path : local + path))
            .timeout(Duration.ofSeconds(15));
        if (!login) b.header("Authorization", "Bearer " + token);
        if (body != null) b.header("Content-Type", login ? "application/x-www-form-urlencoded" : "application/json");
        b.method(method, body == null ? HttpRequest.BodyPublishers.noBody() : HttpRequest.BodyPublishers.ofString(body));
        var res = client.send(b.build(), HttpResponse.BodyHandlers.ofString());
        if (res.statusCode() != expected) {
            System.out.println("Unexpected HTTP " + res.statusCode());
            throw new IllegalStateException();
        }
        return expected == 200 ? json.readTree(res.body()) : null;
    }
    static String login(boolean operator) throws Exception {
        String who = operator ? name : boot;
        String data = "client_id=admin-cli&grant_type=password&username=" + who + "&password=" + secret(who + " password");
        if (operator) {
            String otp = secret("Fresh six-digit authenticator code");
            check(otp.matches("[0-9]{6}"));
            data += "&totp=" + otp;
        }
        String url = (operator ? origin : local) + "/realms/" + (operator ? realm : "master") + "/protocol/openid-connect/token";
        String access = request("POST", url, data, 200).required("access_token").asText();
        check(!access.isBlank());
        return access;
    }
    static JsonNode get(String path) throws Exception { return request("GET", path, null, 200); }
    static String id(JsonNode record) { return UUID.fromString(record.required("id").asText()).toString(); }
    static JsonNode one(JsonNode list, String field, String value) {
        check(list.isArray());
        JsonNode match = null;
        for (var item : list) if (value.equals(item.path(field).asText())) {
            check(match == null);
            match = item;
        }
        return Objects.requireNonNull(match);
    }
    static void enrolled(String user) throws Exception {
        var u = get(user);
        check(name.equals(u.path("username").asText()) && u.path("enabled").asBoolean()
            && "staging-operator@example.invalid".equals(u.path("email").asText())
            && u.path("totp").asBoolean() && u.path("requiredActions").isArray()
            && u.path("requiredActions").isEmpty());
        one(get(user + "/credentials"), "type", "otp");
    }
    static void run() throws Exception {
        check(System.console() != null);
        stage = "temporary admin login";
        String master = token = login(false);
        stage = "account inventory";
        var users = get(root + "/users?max=3");
        check(users.size() == 2);
        String user = root + "/users/" + id(one(users, "username", name));
        String demo = root + "/users/" + id(one(users, "username", "studio-demo"));
        String temp = "/admin/realms/master/users/" + id(one(get("/admin/realms/master/users?exact=true&username=" + boot), "username", boot));
        stage = "MFA and pending actions";
        enrolled(user);
        System.out.println("Operator OTP and completed sign-in actions verified.");
        stage = "management role review";
        String cid = id(one(get(root + "/clients?clientId=realm-management"), "clientId", "realm-management"));
        String roles = "/role-mappings/clients/" + cid;
        check(get(demo + roles + "/composite").isEmpty());
        var role = get(root + "/clients/" + cid + "/roles/manage-users");
        check(!role.path("composite").asBoolean() && "manage-users".equals(role.path("name").asText()));
        var current = get(user + roles + "/composite");
        if (current.isEmpty()) {
            stage = "manage-users assignment";
            request("POST", user + roles, json.writeValueAsString(List.of(role)), 204);
        }
        var assigned = get(user + roles + "/composite");
        check(assigned.size() == 1 && id(assigned.get(0)).equals(id(role)));
        System.out.println("Verified manage-users as the only staging management role.");
        stage = "operator MFA login";
        token = login(true);
        stage = "private operator access";
        check(id(get(demo)).equals(demo.substring(demo.lastIndexOf('/') + 1)));
        request("GET", "/admin/realms/master/users?max=1", null, 403);
        request("GET", root + "/clients?max=1", null, 403);
        System.out.println("Verified private user access and denied master and client listings.");
        token = master;
        stage = "final MFA check";
        enrolled(user);
        stage = "bootstrap disable";
        request("PUT", temp, "{\"enabled\":false}", 204);
        System.out.println("Keycloak accepted disabling cykord-bootstrap.");
        stage = "retired session rejection";
        request("GET", temp, null, 401);
        System.out.println("Verified rejection of the previous bootstrap session.");
    }
    public static void main(String[] args) {
        try { run(); }
        catch (Exception e) {
            System.err.println("Stopped at " + stage + ". Inspect before retrying. No automatic rollback.");
            System.exit(1);
        }
    }
}
JAVA
java -Xmx128m -cp '/opt/keycloak/lib/lib/main/*' "$work/Operator.java" <&9
CYKORD_OPERATOR
