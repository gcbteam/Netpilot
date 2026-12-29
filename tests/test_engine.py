import unittest,copy,tempfile
from pathlib import Path
from unittest.mock import patch
from engine import demo,plan,evaluate,simulate
from documents import spreadsheet,export_zip,recognize
from transport import execute
class PlanTest(unittest.TestCase):
    def test_example(self):
        p=plan(demo());self.assertEqual(p['errors'],[]);self.assertEqual(len(p['configs']),3);self.assertEqual(len(p['tests']),11);self.assertIn('peer 10.255.0.2 as-number 65002',p['configs']['ALG-R1']['commands']);self.assertIn('port trunk allow-pass vlan 10 20 30',p['configs']['ALG-SW1']['commands'])
    def test_bad_vlan(self):
        p=demo();p['interfaces'][0]['vlans']='99';self.assertTrue(plan(p)['errors'])
    def test_duplicate_ip(self):
        p=demo();p['interfaces'][4]['ip_cidr']=p['interfaces'][3]['ip_cidr'];self.assertTrue(any('dupliquée' in e for e in plan(p)['errors']))
    def test_invalid_id(self):
        p=demo();p['devices'][0]['id']='../../escape';self.assertTrue(plan(p)['errors'])
    def test_vpn_overlap(self):
        p=demo();p['vpn'][0]['remote_net']='10.10.10.0/24';self.assertTrue(any('chevauchants' in e for e in plan(p)['errors']))
    def test_simulation(self):
        p=plan(demo());self.assertEqual(simulate(p)['status'],'OK');self.assertEqual(simulate(p,True)['status'],'ÉCHEC');self.assertTrue(all(t['simulated'] for t in simulate(p)['tests']))
    def test_bgp_parser(self):
        t=plan(demo())['tests'][0]
        self.assertEqual(evaluate(t,'10.255.0.2  4 65002  5 4 0 00:02:32 Established 1'),'OK')
        self.assertEqual(evaluate(t,'10.255.0.2 4 65002 0 0 0 00:00:01 Idle 0\n10.1.1.1 4 65005 8 9 0 00:02:02 Established 2'),'ÉCHEC')
        self.assertEqual(evaluate(t,'10.1.1.1 4 65002 5 3 0 00:00:00 Established 1'),'INCONCLUANT')
    def test_ping_parser(self):
        t=plan(demo())['tests'][2]
        self.assertEqual(evaluate(t,'3 packets transmitted, 3 received, 0% packet loss'),'OK')
        self.assertEqual(evaluate(t,'3 packets transmitted, 0 received, 100% packet loss'),'ÉCHEC')
        self.assertEqual(evaluate(t,'invalid interface'),'INCONCLUANT')
    def test_ike_parser(self):
        t=plan(demo())['tests'][4]
        self.assertEqual(evaluate(t,'123 198.51.100.14:4500 vrf1 RD|M v2:2 IP'),'OK')
        self.assertEqual(evaluate(t,'123 198.51.100.14:4500 vrf1 NEG v2:2 IP'),'ÉCHEC')
    def test_ipsec_parser(self):
        t=plan(demo())['tests'][6]
        self.assertEqual(evaluate(t,'IPSec policy name : demo\n Tunnel remote : 198.51.100.14\n [Outbound ESP SAs]\n SPI: 123\n [Inbound ESP SAs]\n SPI: 456'),'OK')
        self.assertEqual(evaluate(t,'Tunnel remote : 198.51.100.14\n [Outbound ESP SAs]\n SPI: 123'),'INCONCLUANT')
    def test_workbook(self):
        p=spreadsheet((Path(__file__).parents[1]/'templates/Prerequis-NetPilot.xlsx').read_bytes())
        self.assertEqual(plan(p)['errors'],[]);self.assertEqual(len(p['tests']),11)
        self.assertEqual(plan(p)['hash'],plan(demo())['hash'])
    def test_export(self):
        import zipfile,io
        with zipfile.ZipFile(io.BytesIO(export_zip(plan(demo())))) as z:
            self.assertIn('LLD.html',z.namelist());self.assertIn('ALG-R1.cfg',z.namelist());self.assertIn('recette.json',z.namelist())
    def test_pdf_extract(self):
        import fitz
        d=fitz.open();page=d.new_page();page.insert_text((50,50),'Topology ALG-SW1 GigabitEthernet0/0/1 10.10.10.1/24');raw=d.tobytes();d.close()
        result=recognize(raw,'topology.pdf');self.assertIn('10.10.10.1/24',result['ips']);self.assertIn('ALG-SW1',result['names'])
    def test_backup_before_write_and_stop(self):
        p=plan(demo());trace=[]
        class Mock:
            def __init__(self,d):self.d=d;self.linux=d['profile']=='linux'
            def run(self,cmd,*args,**kwargs):
                trace.append((self.d['id'],cmd))
                if cmd=='display version':return self.d['model']+' '+self.d['version'],None
                if cmd=='display current-configuration':return '#\nsysname example\n'+'#\n' * 40+'return\n',None
                if cmd=='system-view':raise RuntimeError('fault injected')
                return '',None
            def close(self):pass
        with tempfile.TemporaryDirectory() as tmp,patch('transport.session',side_effect=lambda d,creds:Mock(d)):
            r=execute(p,{},'deploy',tmp,True)
            self.assertEqual(r['status'],'ARRÊTÉ');self.assertEqual(len(r['backups']),3)
            self.assertEqual(sum(1 for _,c in trace if c=='system-view'),1)
            first=next(i for i,(_,c) in enumerate(trace) if c=='system-view')
            self.assertEqual(sum(1 for _,c in trace[:first] if c=='display current-configuration'),3)
            self.assertTrue(all(Path(x).exists() for x in r['backups'].values()))
if __name__=='__main__':unittest.main()
