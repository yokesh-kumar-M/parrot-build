#!/usr/bin/env python3
# Description: Download a binary from Github releases.
# Known Issues:
# - Github ratelimit is 60 requests per hour for unauthenticated requests. Need to do better arg parsing, so we can grab multiple files off the same release. For example linpeas/winpeas makes two requests to grab metadata, when it could just make one.
# - Improve unarchiving releases. For example chainsaw has a zip with chainsaw/*. I put the location to /opt/ so it doesn't create /opt/chainsaw/chainsaw. Zip extract should handle this logic.
# Author: Ippsec
# Version: 1.0

import requests
import sys
import io
import os
import re
import tarfile, gzip, zipfile

def get_github_latest(repo):
    """
    Get the latest release metadata from Github, returns json.
    """
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    response = requests.get(url, headers={"User-Agent": "parrot-build"}, timeout=30)
    response.raise_for_status()
    return response.json()

def get_github_release_url(metadata, regex):
    """
    Get the url for the release file that matches the regex.
    Returns: URL of the Binary
    """
    try:
        regex = re.compile(regex)    
        for item in metadata["assets"]:
            if re.findall(regex, item["name"]):        
                return item["browser_download_url"]
        raise Exception("No matching file found")
    except Exception as e:
        raise Exception(e)

def get_http_binary_file(url):
    """
    Get the binary file from the url. 
    Returns: the binary file in a BytesIO Object.
    """
    response = requests.get(url, headers={"User-Agent": "parrot-build"}, timeout=120)
    response.raise_for_status()
    return io.BytesIO(response.content)

def get_gzip_name(compressed_data, fallback_url=""):
    """
    Get the name of the file inside the gzip file, falling back to the URL
    basename when the gzip FNAME header flag is absent.
    """
    raw = compressed_data.getvalue()
    if len(raw) >= 10 and raw.startswith(b"\x1f\x8b"):
        flags = raw[3]
        if flags & 0x08:  # FNAME flag set
            pos = 10
            if flags & 0x04:  # FEXTRA
                xlen = int.from_bytes(raw[pos:pos + 2], "little")
                pos += 2 + xlen
            name_bytes = raw[pos:].split(b"\x00", 1)[0]
            if name_bytes:
                return name_bytes.decode("utf-8", errors="replace")
        if fallback_url:
            base = fallback_url.split("/")[-1]
            return base[:-3] if base.endswith(".gz") else base
    raise Exception("Unable to identify compression type")
     
def extract_gz(compressed_data, output_directory, name=None, fallback_url=""):
    """
    Extract the gzip file.
    Returns: Nothing
    """
    if not name:
        name = get_gzip_name(compressed_data, fallback_url)
    out_path = os.path.join(output_directory, name)
    with gzip.open(compressed_data, "rb") as gz:
        with open(out_path, "wb") as f_out:
            f_out.write(gz.read())
    if not out_path.endswith(".exe"):
        os.chmod(out_path, 0o755)

def extract_tar(compressed_data, out_file):
    """
    Extract the tar file from the gzip file.
    Returns: Nothing
    """
    gzip_header = compressed_data.getvalue()[:10]
    if gzip_header.startswith(b"\x1f\x8b"):
        compressed_data.seek(0)
        with tarfile.open(fileobj=compressed_data, mode="r:gz") as tar:
            tar.extractall(path=out_file)
            return
    raise Exception("Unable to identify compression type")

def extract_zip(compressed_data, out_file):
    """
    Extract the zip file.
    Returns: Nothing
    """
    try:
        with zipfile.ZipFile(compressed_data, 'r') as zip_ref:
            # If there is only one folder in the zip, go into the folder then extract it        
            # dir = out_file.split("/")[-1] + "/"
            # if zip_ref.infolist()[0].filename == dir:
            #     zip_ref.start_dir = zip_ref.namelist()[0]                            
            zip_ref.extractall(out_file)
    except Exception as e:
        raise Exception(e)
    
    

def get_github_release(repo, regex, output_directory, name=None):
    """
    Get the latest release from Github and download the file that matches the regex.
    Returns: Nothing
    """
    try:
        verify_directory_exists(output_directory)
        metadata = get_github_latest(repo)
        url = get_github_release_url(metadata, regex)
        f_bytes = get_http_binary_file(url)
        
        if url.endswith(".tar.gz"):
            extract_tar(f_bytes, output_directory)
        elif url.endswith(".gz"):
            extract_gz(f_bytes, output_directory, name, fallback_url=url)
        elif url.endswith(".zip"):
            extract_zip(f_bytes, output_directory)
        else:
            if not name:
                # If no name is provided, use the name from the url.
                name = url.split("/")[-1]
            out_path = os.path.join(output_directory, name)
            with open(out_path, "wb") as f_out:
                f_out.write(f_bytes.read())
            if out_path.endswith(".sh"):
                os.chmod(out_path, 0o755)
    except Exception as e:
        raise Exception(e)

def verify_directory_exists(directory):
    """
    Verify that the directory exists, if not create it.
    Returns: Nothing
    """
    try:
        if not os.path.exists(directory):
            os.makedirs(directory)
    except Exception as e:
        raise Exception(e)

if __name__ == "__main__":
    # get number of args
    if len(sys.argv) >= 4:
        repo = sys.argv[1]
        regex = sys.argv[2]
        output_directory = sys.argv[3]
        name = ''
    
        if len(sys.argv) == 5:
            name = sys.argv[4]

        try:            
            get_github_release(repo, regex, output_directory, name)
            sys.exit(0)
        except Exception as e:
            print(e)

    print("Usage: python gitdownload.py <repo> <regex> <output_directory> <name:optional>")    
    print("Example: python gitdownload.py jpillora/chisel _darwin_amd64.gz /tmp chisel_darwin_amd64")
    sys.exit(1)

