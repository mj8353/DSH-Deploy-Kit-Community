import itertools
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import kit
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit
import build_rules
from routes import catalogue, KEYS, REF


class LinuxPrerequisites(unittest.TestCase):
    def test_darwin_does_not_change_vm_user_mapping(self):
        with patch.object(kit.sys, "platform", "darwin"), patch.object(kit, "pm") as pm:
            kit.check_subids()
            pm.assert_not_called()
            self.assertEqual(kit.service_mapping("proxy"), [])
            self.assertEqual(kit.service_mapping("gateway"), [])

    def test_insufficient_id_maps_stop_early(self):
        small = "0 1000 1\n1 100000 65536"
        enough = small + "\n65537 165536 983040"
        with patch.object(kit.sys, "platform", "linux"):
            for maps, kind in [([small], "UID"), ([enough, small], "GID")]:
                with patch.object(kit, "pm", side_effect=maps), self.assertRaisesRegex(RuntimeError, kind+".*584792"):
                    kit.check_subids()

    def test_split_id_ranges_and_service_users(self):
        with patch.object(kit.sys, "platform", "linux"), patch.object(
            kit, "pm", return_value="0 1000 1\n1 100000 65536\n65537 165536 983040"
        ):
            kit.check_subids()
            for name,uid in [("proxy",584792),("gateway",65532)]:
                self.assertEqual(kit.service_mapping(name),[
                    f"--userns=keep-id:uid={uid},gid={uid}", f"--user={uid}:{uid}"
                ])


class Config(unittest.TestCase):
    def test_subsets(self):
        for size in range(1,len(KEYS)+1):
            for mods in itertools.combinations(KEYS,size):
                for lab in (True,False):
                    gw,patch=catalogue(mods,lab)
                    providers=patch[1]['config']['providers']
                    rows=gw['model_list']
                    ids={r['model_name'] for r in rows}
                    self.assertEqual(len(ids),len(rows))
                    self.assertEqual(ids,{m['id'] for p in providers.values() for m in p['models']})
                    self.assertIn(patch[0]['config']['model'],ids)
                    self.assertTrue(all(p["apiKeyEnv"]==REF and p["baseURL"]=="http://litellm:4000/v1" for p in providers.values()))
                    self.assertEqual({r["litellm_params"]["api_key"] for r in rows},{"os.environ/"+KEYS[m] for m in mods})
                    self.assertNotIn('fallbacks',str(gw))
                    if lab:
                        self.assertNotIn('https://',str(gw))
                    else:
                        self.assertNotIn('fixture:',str(gw))
    def test_invalid(self):
        cfg=json.loads((kit.BASE/'config.example.json').read_text())
        for change in (dict(modules=[]),dict(modules=['go','go']),dict(modules=['mystery']),
                       dict(mode='auto'),dict(web_port=cfg["gateway_port"]),dict(web_port=0),dict(key='test')):
            with self.assertRaises(RuntimeError):
                kit.validate(dict(cfg,**change))
    def test_no_local_paths(self):
        for pattern in ('*.py','*.mjs','*/*.mjs','*.json'):
            for file in kit.BASE.glob(pattern):
                self.assertNotIn(str(Path.home())+'/',file.read_text())
                self.assertNotIn('runtime-'+'services/',file.read_text())


class Boundaries(unittest.TestCase):
    def test_only_api_modules(self):
        self.assertEqual(set(KEYS),{"openai","gemini","go"})
        config=json.loads((kit.BASE/'config.example.json').read_text())
        self.assertEqual(config["mode"],"lab")
        self.assertEqual(len(catalogue(config["modules"], True)[0]["model_list"]),27)
        self.assertNotIn("access_log stdio", (kit.BASE/"templates/squid.conf").read_text())

    def test_foreign_instance_and_symlinks(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            root=Path(d).resolve()
            (root/"instance.json").write_text(json.dumps({"owner":"a"*32,"version":1}))
            with self.assertRaisesRegex(RuntimeError,'实例标记'):
                kit.Stack(root)
            (root/"secrets").symlink_to(root)
            with self.assertRaisesRegex(RuntimeError,'重定向'):
                kit.Stack(root)
            with self.assertRaisesRegex(RuntimeError,"拒绝覆盖"):
                kit.init(root,{})

    def test_backup_entries(self):
        from tempfile import TemporaryDirectory
        from snapshot import check_volume
        import tarfile
        with TemporaryDirectory() as d:
            path=Path(d)/'data.tar'
            for name,kind,link in [('/tmp/file',tarfile.REGTYPE,''),('../file',tarfile.REGTYPE,''),
                                  ('data',tarfile.SYMTYPE,'../other'),('file',tarfile.FIFOTYPE,'')]:
                with tarfile.open(path,'w') as archive:
                    info=tarfile.TarInfo(name)
                    info.type=kind
                    info.linkname=link
                    archive.addfile(info)
                with self.assertRaises(RuntimeError):
                    check_volume(path)

    def test_report_privacy(self):
        import usage_report as report
        from types import SimpleNamespace
        sample={"end":report.Decimal("1000.012"),"rows":[dict(model='<script>',ok=1,other=0,input=2,output=2,total=4,
                                       cost=0,recent=True)],"reads":[]}
        with patch.object(report,'gateway',return_value=sample):
            result=report.report(SimpleNamespace(lab=True,models=[]))
        self.assertIn('&lt;script&gt;',result)
        self.assertNotIn('<script>',result)
        self.assertNotIn('https://',result)
        self.assertIn("BEGIN READ ONLY",report.SQL)


class ReleaseChecks(unittest.TestCase):
    def test_gate_blocks_regressions_even_when_downgraded(self):
        self.assertEqual(len(audit.BASELINE),16)
        for cve in audit.BASELINE:
            self.assertEqual(audit.gate([("MEDIUM",cve)]),[cve])
        self.assertEqual(audit.gate([("CRITICAL","NEW")]),["NEW"])
        self.assertEqual(audit.gate([("HIGH","UNRELATED")]),[])

    def test_fail_closed_inventory(self):
        with self.assertRaises(RuntimeError):
            audit.check_packages("gateway",dict(Results=[]))
        packages=[dict(Name=k,Version=v) for k,v in
                  [("litellm","1.115.1"),("meteorjson","3.13.0"),("orjson","3.13.0")]]
        with self.assertRaises(RuntimeError):
            audit.check_packages("gateway",dict(Results=[dict(Packages=packages)]))
        with self.assertRaises(RuntimeError):
            audit.inventory("ID=ubuntu\n# dpkg-query\nii,squid,7.7,,",None)

    def test_unversioned_components(self):
        rows=[{"Name":"./shim/ast"},{"Name":"meteorjson","Version":"3.13.0"},
              {"Name":"litellm","Version":"1.115.1"}]
        data={"Results":[{"Packages":rows}]}
        self.assertIn("meteorjson",audit.check_packages("gateway",data))
        del rows[1]["Version"]
        with self.assertRaises(RuntimeError):
            audit.check_packages("gateway",data)

    def test_pins_and_build_recipe(self):
        for name,(_,pin) in kit.IMAGES.items():
            if name in build_rules.RECIPES:
                _,sources,digest=build_rules.recipe(name,pin)
                self.assertEqual(len(digest),64)
                self.assertTrue(all("@sha256:" in ref for ref in sources))
            if name!="dsh":
                self.assertRegex(pin,r"^sha256:[a-f0-9]{64}$")
        with self.assertRaises(RuntimeError):
            build_rules.recipe("db","sha256:"+"a"*64)

    def test_prebeta_images_rejected(self):
        images=[dict(Architecture="arm64",Os="linux",Labels={"org.opencontainers.image.revision":
                kit.IMAGES["dsh"][1]})]
        with patch.object(kit,"pm",return_value=json.dumps(images)),self.assertRaises(RuntimeError):
            kit.inspect_images([])


if __name__=='__main__':
    unittest.main()
