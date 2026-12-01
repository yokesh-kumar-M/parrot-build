#!/bin/bash
# ==============================================================================
#  Retriever script to headlessly launch Burp Suite and download its CA Certificate
# ==============================================================================

# Search for the Burp Suite jar in a localized, standard path (much faster than root find)
burp=$(find /usr/share/burpsuite -name "burpsuite*.jar" -o -name "burp*.jar" 2>/dev/null | head -n 1)

if [ -z "$burp" ]; then
    # Fallback search if not in standard directory
    burp=$(find /usr/share/ -name "burpsuite*.jar" -o -name "burp*.jar" 2>/dev/null | head -n 1)
fi

# Locate the appropriate Java binary (bundled JRE vs system-wide fallback)
java_bin="/usr/share/burpsuite/jre/bin/java"
if [ ! -f "$java_bin" ]; then
    java_bin=$(which java)
fi

if [ -n "$burp" ] && [ -n "$java_bin" ]; then
    echo "[*] Found Burp Suite Jar: $burp"
    echo "[*] Using Java binary: $java_bin"
    
    # Step 1: Accept the EULA in console mode so ~/.java/.userPrefs/burp/prefs.xml
    # records the current EULA version (avoids a blocking GUI EULA dialog in Xvfb).
    echo "[*] Accepting Burp Suite EULA..."
    { printf 'y\n\n'; sleep 3; } | timeout 15 "$java_bin" -Djava.awt.headless=true -jar "$burp" >/tmp/burp_eula.log 2>&1 || true

    # Step 2: Start Burp with xvfb-run and --use-defaults so it skips the project wizard
    # and binds the proxy listener on 127.0.0.1:8080.
    if command -v xvfb-run &>/dev/null; then
        xvfb-run -a "$java_bin" -jar "$burp" --use-defaults >/tmp/burp_startup.log 2>&1 &
    elif [ -n "${DISPLAY:-}" ]; then
        "$java_bin" -jar "$burp" --use-defaults >/tmp/burp_startup.log 2>&1 &
    else
        { printf 'y\n\n'; sleep 60; } | timeout 60 "$java_bin" -Djava.awt.headless=true -jar "$burp" --use-defaults >/tmp/burp_startup.log 2>&1 &
    fi
    burp_pid=$!
    
    # Loop and check if the port is open and we can download the certificate
    echo "[*] Waiting for Burp Suite web server to start up..."
    for i in {1..25}; do
        if curl -sf http://localhost:8080/cert -o /tmp/cacert.der; then
            echo "[+] Successfully downloaded Burp Suite CA Certificate!"
            kill "$burp_pid" 2>/dev/null || true
            exit 0
        fi
        sleep 2
    done
    
    kill "$burp_pid" 2>/dev/null || true
    echo "[-] Error: Failed to retrieve Burp Suite CA Certificate (Timeout)."
    tail -n 20 /tmp/burp_startup.log 2>/dev/null || true
    exit 1
else
    echo "[-] Error: Could not locate Burp Suite or Java."
    exit 1
fi
