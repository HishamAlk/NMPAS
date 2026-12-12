"""Create a meeting QR from a Tunnel HTTPS URL, entirely offline."""
import argparse
from pathlib import Path
from urllib.parse import urlparse,urlunparse,parse_qsl,urlencode
from .schema import ROOT

def main():
    p=argparse.ArgumentParser(description='Make QR for the running NMPAS exhibition server')
    p.add_argument('--url',required=True,help='Your stable HTTPS Tailscale Funnel URL, e.g. https://your-pc.your-tailnet.ts.net')
    p.add_argument('--out',default='NMPAS_discussion_QR.png')
    a=p.parse_args()
    url=urlparse(a.url.strip())
    if url.scheme!='https' or not url.hostname or url.username or url.password or url.fragment or url.port or url.path not in ('','/') or url.query:
        p.error('Enter only the public HTTPS base URL, with no port, path, query or fragment')
    invite_file=ROOT/'results'/'exhibit_invitation.txt'
    if not invite_file.exists():p.error('Start the NMPAS server with --exhibit first')
    invite=invite_file.read_text(encoding='ascii').strip()
    if not invite:p.error('Missing invitation code')
    url=urlunparse((url.scheme,url.netloc,'/', '',urlencode({'invite':invite}),'') )
    try:import qrcode
    except ImportError:p.error('Missing qrcode package. Install with pip install -r requirements.txt')
    img=qrcode.make(url,error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=12,border=4)
    path=Path(a.out).resolve();img.save(path)
    print('QR image saved:',path)
    print('Keep the QR private: it contains your persistent NMPAS guest invitation.')
    print('As long as the Tailscale device hostname and saved invitation remain unchanged, this QR is reusable across restarts.')
if __name__=='__main__':main()
