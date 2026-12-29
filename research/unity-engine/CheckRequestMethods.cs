using System;
using System.IO;
using System.Reflection;
internal static class CheckSurfaces {
        internal static MethodInfo Select(Type owner,string name,bool shared,params Type[] arguments){
            MethodInfo match=null;
            foreach(var m in owner.GetMethods(BindingFlags.Public|BindingFlags.Static|BindingFlags.Instance|BindingFlags.DeclaredOnly)){
                if(m.Name!=name||m.IsStatic!=shared||m.IsGenericMethod||m.ContainsGenericParameters)continue;
                var args=m.GetParameters();
                if(args.Length!=arguments.Length)continue;
                bool exact=true;
                for(int i=0;i<args.Length;i++)if(args[i].ParameterType!=arguments[i])exact=false;
                if(!exact)continue;
                if(match!=null)throw new AmbiguousMatchException(name);
                match=m;
            }
            if(match==null)throw new MissingMethodException(owner.Name,name);
            return match;
        }

    static int Main(){
        try {
            string folder=Environment.CurrentDirectory;
            var core=Assembly.LoadFrom(Path.Combine(folder,"UnityEngine.CoreModule.dll"));
            var bundle=Assembly.LoadFrom(Path.Combine(folder,"UnityEngine.AssetBundleModule.dll"));
            var t=bundle.GetType("UnityEngine.AssetBundle",true);
            Type operation=core.GetType("UnityEngine.AsyncOperation",true);
            int count=0;
            foreach(var m in t.GetMethods(BindingFlags.Public|BindingFlags.Instance)) {
                if(m.Name=="LoadAllAssetsAsync"&&m.GetParameters().Length==0){
                    count++;Console.WriteLine("overload arity="+m.GetGenericArguments().Length+" instance="+(!m.IsStatic));
                }
            }
            Console.WriteLine("matches "+count);
            try {
                var original=t.GetMethod("LoadAllAssetsAsync",Type.EmptyTypes);
                Console.WriteLine("original selected generic="+original.IsGenericMethod);
            } catch(AmbiguousMatchException){Console.WriteLine("original AmbiguousMatchException");}
            var methods=new[]{Select(t,"LoadFromFileAsync",true,typeof(string),typeof(uint)),
                             Select(t,"LoadAllAssetsAsync",false),
                             Select(t,"LoadAssetAsync",false,typeof(string),typeof(Type)),
                             Select(t,"LoadAssetWithSubAssetsAsync",false,typeof(string),typeof(Type))};
            foreach(var method in methods){
                if(method.IsGenericMethod||!operation.IsAssignableFrom(method.ReturnType)||method.GetMethodBody()==null)throw new Exception("signature");
                Console.WriteLine("validated "+method.Name+" "+method.GetParameters().Length+" "+method.ReturnType.Name);
            }
            try {Select(t,"LoadAllAssetsAsync",true);throw new Exception("wrong receiver accepted");}
            catch(MissingMethodException){}
            try {Select(t,"LoadAssetAsync",false,typeof(string),typeof(UInt32));throw new Exception("wrong types accepted");}
            catch(MissingMethodException){}
            Console.WriteLine("PASS 4 validated methods, two unavailable cases, no real operations invoked");
            return 0;
        } catch(Exception e){Console.Error.WriteLine(e.GetType().Name+" "+e.Message);return 1;}
    }
}
