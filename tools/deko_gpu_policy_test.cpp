#include "stage_binding.h"
#include "early_depth.h"
#include <array>
#include <cstdio>
using namespace eot::nx::deko;
int main(){
 int objects[2]{};const int* values[]={nullptr,&objects[0],&objects[1]};unsigned cases=0;
 for(unsigned a=0;a<27;++a)for(unsigned b=0;b<27;++b)for(bool known:{false,true}){
  const int* before[3];const int* after[3];unsigned x=a,y=b;
  for(unsigned i=0;i<3;++i){before[i]=values[x%3];after[i]=values[y%3];x/=3;y/=3;}
  auto mask=ChangedShaderStages(known,before,after);
  for(unsigned i=0;i<3;++i){
   if(bool(mask&(1u<<i))!=(!known || before[i]!=after[i]))return 2;
   const int* state=(mask&(1u<<i))?after[i]:before[i];if(state!=after[i])return 3;
  }++cases;
 }
 for(unsigned ops=0;ops<(1u<<18);++ops){
  bool front=(ops&0x1ffu)==0,back=(ops>>9)==0; // KEEP=0, seven non-KEEP ops
  for(bool depth:{false,true})for(bool stencil:{false,true})for(unsigned mask:{0u,1u,128u,255u}){
   const bool writes=depth || (stencil && mask && !(front&&back));
   if(EarlyDepthSafe(depth,stencil,mask,front,back)==writes)return 4;
   ++cases;
  }
 }
 std::printf("PASS: %u stage transition and exhaustive depth/stencil write-eligibility cases\n",cases);
}
