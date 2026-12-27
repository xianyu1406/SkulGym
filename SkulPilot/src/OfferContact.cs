using System;
namespace SkulGym {
    // A pivot alone is a poor proxy for the trigger of a wide or offset object.
    // The caller has already chosen an active, affordable, usable interaction.
    internal static class OfferContact {
        internal static bool Within(int chosen,int focus,bool shown,bool instant,bool held,
                                      bool grounded,float dx,float dy,bool proximityOnly){
            if(chosen==0 || focus!=0 && focus!=chosen)return false;
            bool direct=focus==chosen;
            if(direct && shown && instant && !held)return true;
            bool near=direct || Math.Abs(dx)<(held?.82f:1.52f);
            return (direct||shown||proximityOnly)&&near&&(grounded||Math.Abs(dy)<1.32f);
        }
    }
}
